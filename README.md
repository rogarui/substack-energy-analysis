# Spanish electricity maps by province

Generate reproducible, publication-ready maps for any Spanish province using Python and Plotly Graph Objects.

The tool creates:

- a map of Red Electrica transmission nodes at 220 and 400 kV;
- a map of wind and solar PV installations from the ESIOS public layer;
- CSV exports containing the plotted points and a renewable-installation summary.

## Quick start

Python 3.11 or newer is recommended.

```bash
python -m venv .venv
python -m pip install -r requirements.txt
```

Generate charts for one or more provinces:

```bash
python generate_province_charts.py --province Lugo --province Lleida
```

Highlight exact REE node names:

```bash
python generate_province_charts.py \
  --province Lleida \
  --highlight "ALBATARREC 220" \
  --highlight "MANGRANERS 220"
```

If Kaleido cannot find a compatible Chrome installation, generate only the interactive HTML files:

```bash
python generate_province_charts.py --province Tarragona --html-only
```

By default, results are written to `provincial_outputs/`, with one folder per province.

## Data sources

- **Transmission nodes:** Red Electrica public `getnodes` endpoints for 220 and 400 kV.
- **Wind and solar PV installations:** ESIOS public FeatureServer layer, dated May 2025.
- **Provincial boundaries:** Nominatim / OpenStreetMap.

Full URLs and methodological details are documented in [`sources_and_methodology.md`](sources_and_methodology.md).

## Interpretation notes

The program caches provincial boundaries to avoid repeated Nominatim requests. REE nodes are assigned to provinces by spatially clipping their coordinates. Renewable installations use the province field published by ESIOS.

Node presence is not the same as available connection capacity. The ESIOS installation layer is a cartographic snapshot dated May 2025 and does not replace a current administrative registry. Node highlights are manual because REE's Top 30 classification is not included in the `getnodes` endpoints.

