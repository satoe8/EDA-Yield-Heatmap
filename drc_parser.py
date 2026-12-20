"""Parse DRC result reports from open-source EDA tools into one table.

Supported inputs:
  * Magic DRC reports, as written by OpenLane (``drc_violations.magic.rpt``
    or ``drc.rpt``): a cell name, then for each rule a description line and
    one "llx lly urx ury" box per violation, in microns.
  * KLayout report databases (``.lyrdb`` / ``.xml``), the XML format KLayout
    and OpenLane use for DRC markers. Geometry values (box, polygon, edge,
    edge-pair, path) are reduced to their bounding box.
  * A plain CSV that already has X_Coord and Y_Coord columns (the original
    mock format), so older inputs keep working.

Every parser returns a pandas DataFrame with these columns:
  Error_ID, Source, Rule_Violated, Layer, Description,
  X1, Y1, X2, Y2, X_Coord, Y_Coord
where X_Coord/Y_Coord is the centre of the violation's bounding box.
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from pathlib import Path

import pandas as pd

COLUMNS = [
    "Error_ID", "Source", "Rule_Violated", "Layer", "Description",
    "X1", "Y1", "X2", "Y2", "X_Coord", "Y_Coord",
]

_SEPARATOR = re.compile(r"^-{10,}\s*$")
_NUMBER = r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?"
# Magic boxes: four numbers, optionally suffixed with "um" (newer OpenLane).
_MAGIC_BOX = re.compile(
    r"^\s*(" + _NUMBER + r")(?:um)?\s+(" + _NUMBER + r")(?:um)?\s+("
    + _NUMBER + r")(?:um)?\s+(" + _NUMBER + r")(?:um)?\s*$"
)
# Rule code in parentheses at the end of a Magic description, e.g. "(met2.2)".
_MAGIC_RULE_CODE = re.compile(r"\(([A-Za-z][\w\-]*\.[\w\-.]+)\)\s*$")
_POINT = re.compile(r"(" + _NUMBER + r")\s*,\s*(" + _NUMBER + r")")
_GEOMETRY_TYPES = ("box", "polygon", "edge-pair", "edge", "path")


def _layer_from_rule(rule: str) -> str:
    """Best-effort layer name from a rule code: 'met2.2' -> 'met2'."""
    if not rule:
        return ""
    return rule.split(".", 1)[0]


def _finish(rows: list[dict]) -> pd.DataFrame:
    df = pd.DataFrame(rows, columns=COLUMNS)
    if df.empty:
        return df
    df["Error_ID"] = range(1, len(df) + 1)
    df["X_Coord"] = (df["X1"] + df["X2"]) / 2
    df["Y_Coord"] = (df["Y1"] + df["Y2"]) / 2
    return df


def parse_magic_report(path: str | Path) -> pd.DataFrame:
    """Parse a Magic DRC report written by OpenLane's magic_drc script."""
    lines = Path(path).read_text(errors="replace").splitlines()
    rows: list[dict] = []
    current_desc = None
    expect_desc = False

    for raw in lines:
        line = raw.rstrip()
        if not line.strip() or line.lstrip().startswith("[INFO]"):
            continue
        if _SEPARATOR.match(line):
            # A separator ends the header or a rule block; the next
            # non-box line is a new rule description.
            expect_desc = True
            continue
        box = _MAGIC_BOX.match(line)
        if box and current_desc is not None:
            x1, y1, x2, y2 = (float(v) for v in box.groups())
            code = _MAGIC_RULE_CODE.search(current_desc)
            rule = code.group(1) if code else current_desc
            rows.append({
                "Source": "magic",
                "Rule_Violated": rule,
                "Layer": _layer_from_rule(code.group(1)) if code else "",
                "Description": current_desc,
                "X1": min(x1, x2), "Y1": min(y1, y2),
                "X2": max(x1, x2), "Y2": max(y1, y2),
            })
            continue
        if expect_desc:
            current_desc = line.strip()
            expect_desc = False
        # The very first line (the cell name) falls through here and is
        # ignored, because no separator has been seen yet.
    return _finish(rows)


def _strip_ns(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _category_descriptions(root: ET.Element) -> dict[str, str]:
    """Map dotted category paths ('a.b') to their descriptions."""
    out: dict[str, str] = {}

    def walk(container: ET.Element, prefix: str) -> None:
        for cat in container:
            if _strip_ns(cat.tag) != "category":
                continue
            name = (cat.findtext("name") or "").strip()
            path = f"{prefix}.{name}" if prefix else name
            out[path] = (cat.findtext("description") or "").strip()
            sub = cat.find("categories")
            if sub is not None:
                walk(sub, path)

    cats = root.find("categories")
    if cats is not None:
        walk(cats, "")
    return out


def _bbox_from_value(text: str):
    """Return (x1, y1, x2, y2) for a geometry value string, or None."""
    kind, _, body = text.partition(":")
    if kind.strip().lower() not in _GEOMETRY_TYPES:
        return None
    pts = [(float(x), float(y)) for x, y in _POINT.findall(body)]
    if not pts:
        return None
    xs, ys = zip(*pts)
    return min(xs), min(ys), max(xs), max(ys)


def parse_klayout_rdb(path: str | Path) -> pd.DataFrame:
    """Parse a KLayout report database (lyrdb XML)."""
    root = ET.parse(path).getroot()
    descriptions = _category_descriptions(root)
    rows: list[dict] = []
    items = root.find("items")
    for item in (items if items is not None else []):
        if _strip_ns(item.tag) != "item":
            continue
        category = (item.findtext("category") or "").strip()
        # Quoted names such as '1/0'.A keep their quotes in the file.
        rule = category.replace("'", "").replace('"', "")
        values = item.find("values")
        boxes = []
        for val in (values if values is not None else []):
            bbox = _bbox_from_value(val.text or "")
            if bbox:
                boxes.append(bbox)
        if not boxes:
            continue  # text-only marker: nothing to place on the die
        # One marker per item, covering all of its shapes.
        x1 = min(b[0] for b in boxes)
        y1 = min(b[1] for b in boxes)
        x2 = max(b[2] for b in boxes)
        y2 = max(b[3] for b in boxes)
        rows.append({
            "Source": "klayout",
            "Rule_Violated": rule,
            "Layer": _layer_from_rule(rule),
            "Description": descriptions.get(category, descriptions.get(rule, "")),
            "X1": x1, "Y1": y1, "X2": x2, "Y2": y2,
        })
    return _finish(rows)


def parse_csv(path: str | Path) -> pd.DataFrame:
    """Read an already-structured CSV with X_Coord and Y_Coord columns."""
    df = pd.read_csv(path)
    missing = {"X_Coord", "Y_Coord"} - set(df.columns)
    if missing:
        raise ValueError(f"{path}: CSV is missing columns {sorted(missing)}")
    df = df.copy()
    df["Source"] = "csv"
    for col in ("Rule_Violated", "Layer", "Description"):
        if col not in df.columns:
            df[col] = ""
    for col, src in (("X1", "X_Coord"), ("X2", "X_Coord"),
                     ("Y1", "Y_Coord"), ("Y2", "Y_Coord")):
        if col not in df.columns:
            df[col] = df[src]
    if "Error_ID" not in df.columns:
        df["Error_ID"] = range(1, len(df) + 1)
    return df[COLUMNS]


def detect_format(path: str | Path) -> str:
    """Guess the report format from the file's first characters."""
    head = Path(path).read_text(errors="replace")[:4096].lstrip()
    if head.startswith("<?xml") or "<report-database" in head:
        return "klayout"
    first_line = head.splitlines()[0] if head else ""
    if "," in first_line and "X_Coord" in first_line:
        return "csv"
    return "magic"


def parse_report(path: str | Path, fmt: str = "auto") -> pd.DataFrame:
    """Parse any supported report. fmt is 'auto', 'magic', 'klayout' or 'csv'."""
    if fmt == "auto":
        fmt = detect_format(path)
    parsers = {
        "magic": parse_magic_report,
        "klayout": parse_klayout_rdb,
        "csv": parse_csv,
    }
    if fmt not in parsers:
        raise ValueError(f"unknown format {fmt!r}")
    return parsers[fmt](path)


def summarize(df: pd.DataFrame, top: int = 10) -> pd.DataFrame:
    """Violation counts per rule, largest first."""
    if df.empty:
        return pd.DataFrame(columns=["Rule_Violated", "Count"])
    return (df.groupby("Rule_Violated").size()
              .sort_values(ascending=False).head(top)
              .rename("Count").reset_index())


def hotspots(df: pd.DataFrame, bin_um: float = 50.0, top: int = 5) -> pd.DataFrame:
    """Grid the die into bin_um squares and return the busiest squares."""
    if df.empty:
        return pd.DataFrame(columns=["X_Bin_um", "Y_Bin_um", "Count", "Top_Rule"])
    binned = df.assign(
        X_Bin_um=(df["X_Coord"] // bin_um) * bin_um,
        Y_Bin_um=(df["Y_Coord"] // bin_um) * bin_um,
    )
    grouped = binned.groupby(["X_Bin_um", "Y_Bin_um"])
    out = grouped.size().rename("Count").to_frame()
    out["Top_Rule"] = grouped["Rule_Violated"].agg(lambda s: s.value_counts().index[0])
    return out.sort_values("Count", ascending=False).head(top).reset_index()
