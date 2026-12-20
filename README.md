# EDA Yield & Spatial Defect Heatmap Generator

A lightweight, Python-based Electronic Design Automation (EDA) utility designed to parse raw physical design error logs (DRC/LVS) and visualize spatial defect clustering on silicon dies. 

During test-chip tape-outs, reading through thousands of lines of text-based Design Rule Check (DRC) violations is a significant bottleneck. This tool automates log parsing and generates a spatial density heatmap, allowing Process Integration and Layout Engineers to instantly identify systemic layout failures (e.g., routing density issues, CMP vulnerabilities, or lithography focus hot-spots) based on X/Y coordinate clustering.

## Features
* **Automated Log Parsing:** Utilizes `pandas` to extract X/Y coordinates, error types, and layer data from standard EDA output logs (CSV/text format).
* **Spatial Density Visualization:** Leverages `seaborn` and `matplotlib` Kernel Density Estimation (KDE) to overlay a thermal density map on a simulated die area.
* **Defect Categorization:** Plots individual layout violations (e.g., Min_Spacing, Enclosure, Density) with distinct markers for root-cause isolation.

## Example Output
Below is a generated spatial distribution based on a simulated layout error log, successfully isolating a high-density failure zone near the `(500, 500)` coordinate.

![DRC Spatial Defect Distribution](drc_spatial_heatmap.png)

## Supported inputs
`drc_parser.py` turns DRC results from open-source EDA tools into one table (rule, layer, bounding box, centre point):
* **Magic DRC reports** as written by OpenLane (`drc_violations.magic.rpt`).
* **KLayout report databases** (`.lyrdb` / `.xml`), the XML format KLayout and OpenLane use for DRC markers. Box, polygon, edge, edge-pair and path markers are reduced to their bounding box.
* **Structured CSV** with `X_Coord` / `Y_Coord` columns (the original mock format).

The format is detected automatically. Besides the plot, the tool prints violation counts per rule and the busiest grid squares on the die, which is where a systematic layout problem usually shows up.

## Usage
1. Install Python 3 with `pandas`, `matplotlib` and `seaborn`.
2. Run it on a report:
   ```bash
   python3 drc_heatmap.py                                   # mock CSV demo
   python3 drc_heatmap.py path/to/drc_violations.magic.rpt  # Magic report
   python3 drc_heatmap.py path/to/drc.lyrdb --die-width 160 --die-height 100
   python3 drc_heatmap.py report.rpt --no-plot --csv-out violations.csv
   ```
   `--bin` sets the hotspot grid size in µm (default 50).

The files in `samples/` are small synthetic reports in the Magic and KLayout formats, used by the tests. Run the tests with `python3 -m pytest tests`.
