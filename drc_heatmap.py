"""Plot DRC violations on the die and overlay a density heat map.

Examples:
  python3 drc_heatmap.py                                # mock CSV demo
  python3 drc_heatmap.py drc_violations.magic.rpt       # Magic report
  python3 drc_heatmap.py drc.lyrdb --die-width 160 --die-height 100
"""

from __future__ import annotations

import argparse
import sys

from drc_parser import hotspots, parse_report, summarize


def generate_yield_heatmap(df, chip_width, chip_height,
                           out_path="drc_spatial_heatmap.png", title=None):
    # Plotting libraries are imported here so the parser and summaries
    # work even where matplotlib/seaborn are not installed.
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import seaborn as sns

    plt.figure(figsize=(8, 8 * chip_height / chip_width if chip_width else 8))
    plt.xlim(0, chip_width)
    plt.ylim(0, chip_height)

    # Individual violations, coloured by rule.
    sns.scatterplot(
        data=df, x="X_Coord", y="Y_Coord",
        hue="Rule_Violated", palette="deep", s=60, edgecolor="black", zorder=2,
    )

    # A density surface needs a few distinct points to be meaningful.
    distinct = df[["X_Coord", "Y_Coord"]].drop_duplicates()
    if len(distinct) >= 3:
        sns.kdeplot(
            x=df["X_Coord"], y=df["Y_Coord"],
            cmap="Reds", fill=True, alpha=0.5, bw_adjust=0.8, zorder=1,
        )

    plt.title(title or "DRC Spatial Defect Distribution & Yield Heatmap")
    plt.xlabel("Die X-Coordinate (µm)")
    plt.ylabel("Die Y-Coordinate (µm)")
    plt.grid(True, linestyle="--", alpha=0.6)
    plt.legend(title="Violation Type", fontsize="small")
    plt.tight_layout()
    plt.savefig(out_path, dpi=300)
    plt.close()
    print(f"EDA Yield Heatmap generated: {out_path}")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("report", nargs="?", default="mock_drc_errors.csv",
                    help="Magic .rpt, KLayout .lyrdb/.xml, or CSV (default: mock CSV)")
    ap.add_argument("--format", default="auto",
                    choices=["auto", "magic", "klayout", "csv"])
    ap.add_argument("--die-width", type=float,
                    help="die width in µm (default: from the data, or 1000 for the mock CSV)")
    ap.add_argument("--die-height", type=float, help="die height in µm")
    ap.add_argument("--bin", type=float, default=50.0,
                    help="hotspot grid size in µm (default 50)")
    ap.add_argument("--out", default="drc_spatial_heatmap.png")
    ap.add_argument("--csv-out", help="also save the parsed violations as CSV")
    ap.add_argument("--no-plot", action="store_true",
                    help="print the summary only")
    args = ap.parse_args(argv)

    df = parse_report(args.report, args.format)
    print(f"Parsed {len(df)} violations from {args.report}")

    if args.csv_out:
        df.to_csv(args.csv_out, index=False)
        print(f"Parsed table saved: {args.csv_out}")

    if df.empty:
        print("No violations to plot. The layout is DRC-clean for this report.")
        return 0

    print("\nViolations by rule:")
    print(summarize(df).to_string(index=False))
    print(f"\nBusiest {args.bin:g} µm squares:")
    print(hotspots(df, args.bin).to_string(index=False))

    if args.no_plot:
        return 0

    if args.report == "mock_drc_errors.csv" and not args.die_width:
        width, height = 1000.0, 1000.0   # the original simulated die
    else:
        width = args.die_width or float(df["X2"].max()) * 1.05
        height = args.die_height or float(df["Y2"].max()) * 1.05
    generate_yield_heatmap(df, width, height, args.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
