from pathlib import Path

import pytest

from drc_parser import detect_format, hotspots, parse_report, summarize

ROOT = Path(__file__).resolve().parent.parent
SAMPLES = ROOT / "samples"


def test_magic_report():
    df = parse_report(SAMPLES / "sample_magic_drc.rpt")
    assert len(df) == 7
    assert df["Rule_Violated"].value_counts()["met2.2"] == 4
    assert set(df["Layer"]) == {"met2", "met1", "via"}
    first = df.iloc[0]
    assert first["X_Coord"] == pytest.approx((81.2 + 81.34) / 2)
    assert first["Y_Coord"] == pytest.approx((50.1 + 50.6) / 2)
    assert first["Description"].startswith("Metal2 spacing")


def test_magic_clean_report(tmp_path):
    # Same shape as an OpenLane signoff report with no violations.
    rpt = tmp_path / "clean.rpt"
    rpt.write_text("telemetry_top\n" + "-" * 40 + "\n[INFO] COUNT: 0\n"
                   "[INFO] Should be divided by 3 or 4\n")
    assert parse_report(rpt).empty


def test_magic_um_suffix(tmp_path):
    rpt = tmp_path / "um.rpt"
    rpt.write_text("top\n" + "-" * 40 + "\nPoly spacing (poly.2)\n" + "-" * 40
                   + "\n 1.000um 2.000um 3.000um 4.000um\n" + "-" * 40 + "\n")
    df = parse_report(rpt)
    assert len(df) == 1 and df.iloc[0]["X_Coord"] == 2.0


def test_klayout_rdb():
    path = SAMPLES / "sample_klayout_drc.lyrdb"
    assert detect_format(path) == "klayout"
    df = parse_report(path)
    assert len(df) == 3  # the text-only marker has no location
    assert list(df["Rule_Violated"]) == ["m2.2", "m2.2", "li.3"]
    assert df.iloc[0]["X1"] == pytest.approx(81.2)
    assert df.iloc[0]["X2"] == pytest.approx(81.34)
    assert df.iloc[2]["Description"].startswith("Local interconnect")


def test_mock_csv_still_works():
    df = parse_report(ROOT / "mock_drc_errors.csv")
    assert len(df) == 10
    assert "Min_Width" in set(df["Rule_Violated"])


def test_summary_and_hotspots():
    df = parse_report(SAMPLES / "sample_magic_drc.rpt")
    assert summarize(df).iloc[0]["Rule_Violated"] == "met2.2"
    hs = hotspots(df, bin_um=10)
    assert hs.iloc[0]["Count"] == 5        # the cluster near (81, 50)
    assert hs.iloc[0]["Top_Rule"] == "met2.2"
