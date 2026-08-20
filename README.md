# Substack energy analysis

Code, data methodology and reproducible visualisations accompanying a series of Substack articles on electricity markets and the energy transition.

Each article is kept in a self-contained project folder with its own instructions, dependencies and methodological notes. The analyses use public data sources and favour reproducible Python workflows built with Plotly Graph Objects.

## Projects

| Date | Analysis | Contents |
| --- | --- | --- |
| 2026-08 | [Galicia vs Catalonia: electricity market and grid](202608_galicia_vs_catalonia_electricity/) | Provincial transmission-node maps, wind and solar installation maps, source methodology and reusable Python code |

## Repository structure

```text
substack-energy-analysis/
├── README.md
└── YYYYMM_project_name/
    ├── README.md
    ├── requirements.txt
    ├── source code
    └── sources_and_methodology.md
```

Data cut-off dates and interpretation limits are documented separately inside each project. A public map layer or API should not automatically be interpreted as an administrative registry, live connection capacity or operational status.


