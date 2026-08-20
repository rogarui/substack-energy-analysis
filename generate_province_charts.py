"""Generate provincial grid and renewable-installation maps with Plotly GO.

Sources:
- 220/400 kV nodes: Red Eléctrica public getnodes endpoints.
- Wind and solar PV: ESIOS public FeatureServer layer (May 2025).
- Provincial boundaries: Nominatim/OpenStreetMap.

Example:
    python generate_province_charts.py --province Lugo --province Lleida

The script creates interactive HTML, PNG and CSV files. Use --html-only when
Kaleido or Chrome are not available. Results are stored in one directory per
province.
"""

from __future__ import annotations

import argparse
import json
import math
import re
import time
import unicodedata
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

import pandas as pd
import plotly.graph_objects as go


REE_NODES_URL = "https://www.ree.es/es/access_grid/getnodes"
ESIOS_LAYER_URL = (
    "https://georedservices.ree.es/arcgis_ags2/rest/services/Hosted/"
    "ESIOS_2025052209/FeatureServer/0/query"
)
NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"
USER_AGENT = "provincial-power-maps/1.0 (educational and reproducible use)"

NAVY = "#17324D"
BLUE = "#2D78B7"
RED = "#D95D5D"
GREEN = "#57A773"
SOLAR = "#F2A900"
HIGHLIGHT = "#D21878"
LIGHT = "#EEF3F6"
MID = "#A8B6C1"
TEXT = "#20303C"


def http_json(url: str, params: dict | None = None, timeout: int = 90) -> object:
    """Descarga JSON con un User-Agent explícito y mensajes de error útiles."""
    if params:
        url = f"{url}?{urlencode(params)}"
    request = Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    with urlopen(request, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8-sig"))


def slugify(value: str) -> str:
    normalized = unicodedata.normalize("NFKD", value)
    ascii_value = normalized.encode("ascii", "ignore").decode("ascii").lower()
    return re.sub(r"[^a-z0-9]+", "_", ascii_value).strip("_")


def normalize(value: str) -> str:
    normalized = unicodedata.normalize("NFKD", str(value))
    return normalized.encode("ascii", "ignore").decode("ascii").upper().strip()


def point_in_ring(x: float, y: float, ring: list[list[float]]) -> bool:
    inside = False
    j = len(ring) - 1
    for i in range(len(ring)):
        xi, yi = ring[i][:2]
        xj, yj = ring[j][:2]
        if (yi > y) != (yj > y):
            x_cross = (xj - xi) * (y - yi) / ((yj - yi) or 1e-15) + xi
            if x < x_cross:
                inside = not inside
        j = i
    return inside


def point_in_polygon(x: float, y: float, polygon: list[list[list[float]]]) -> bool:
    if not polygon or not point_in_ring(x, y, polygon[0]):
        return False
    return not any(point_in_ring(x, y, hole) for hole in polygon[1:])


def polygons(geometry: dict) -> list[list[list[list[float]]]]:
    if geometry["type"] == "Polygon":
        return [geometry["coordinates"]]
    if geometry["type"] == "MultiPolygon":
        return geometry["coordinates"]
    raise ValueError(f"Unsupported geometry: {geometry['type']}")


def exteriors(geometry: dict) -> list[list[list[float]]]:
    return [polygon[0] for polygon in polygons(geometry)]


def point_in_geometry(x: float, y: float, geometry: dict) -> bool:
    return any(point_in_polygon(x, y, polygon) for polygon in polygons(geometry))


def geometry_bbox(geometry: dict) -> tuple[float, float, float, float]:
    coords = [point for ring in exteriors(geometry) for point in ring]
    xs = [float(point[0]) for point in coords]
    ys = [float(point[1]) for point in coords]
    return min(xs), min(ys), max(xs), max(ys)


def perpendicular_distance(point: list, start: list, end: list) -> float:
    if start[:2] == end[:2]:
        return math.dist(point[:2], start[:2])
    x, y = point[:2]
    x1, y1 = start[:2]
    x2, y2 = end[:2]
    return abs((y2 - y1) * x - (x2 - x1) * y + x2 * y1 - y2 * x1) / math.hypot(
        y2 - y1, x2 - x1
    )


def rdp(points: list, epsilon: float = 0.003) -> list:
    """Simplificación Douglas-Peucker para aligerar el HTML del contorno."""
    if len(points) < 3:
        return points
    distances = [perpendicular_distance(p, points[0], points[-1]) for p in points[1:-1]]
    index, maximum = max(enumerate(distances, start=1), key=lambda item: item[1])
    if maximum > epsilon:
        return rdp(points[: index + 1], epsilon)[:-1] + rdp(points[index:], epsilon)
    return [points[0], points[-1]]


def get_province_boundary(province: str, cache_dir: Path) -> dict:
    """Obtiene y cachea el límite administrativo provincial de Nominatim."""
    cache_file = cache_dir / f"limite_{slugify(province)}.json"
    if cache_file.exists():
        return json.loads(cache_file.read_text(encoding="utf-8"))["geojson"]

    queries = [f"Provincia de {province}, España", f"{province}, España"]
    candidates: list[dict] = []
    for query in queries:
        response = http_json(
            NOMINATIM_URL,
            {
                "q": query,
                "format": "jsonv2",
                "polygon_geojson": 1,
                "addressdetails": 1,
                "countrycodes": "es",
                "limit": 10,
            },
        )
        candidates = [
            item
            for item in response
            if item.get("geojson", {}).get("type") in {"Polygon", "MultiPolygon"}
            and item.get("category") == "boundary"
            and item.get("type") == "administrative"
        ]
        if candidates:
            break
        time.sleep(1.1)

    if not candidates:
        raise RuntimeError(f"No valid provincial boundary was found for: {province}")

    # Las provincias españolas suelen ser admin_level=6. Si Nominatim no lo
    # devuelve, se prioriza el resultado con mayor importancia.
    candidates.sort(
        key=lambda item: (str(item.get("extratags", {}).get("admin_level")) == "6", item.get("importance", 0)),
        reverse=True,
    )
    selected = candidates[0]
    cache_file.write_text(json.dumps(selected, ensure_ascii=False), encoding="utf-8")
    time.sleep(1.1)  # Respeto a la política pública de Nominatim.
    return selected["geojson"]


def get_ree_nodes(boundary: dict) -> pd.DataFrame:
    xmin, ymin, xmax, ymax = geometry_bbox(boundary)
    rows: list[dict] = []
    for kv in (220, 400):
        response = http_json(REE_NODES_URL, {"vol": kv, "group": "GI"})
        for item in response.values():
            lon, lat = float(item["lng"]), float(item["lat"])
            if xmin <= lon <= xmax and ymin <= lat <= ymax and point_in_geometry(lon, lat, boundary):
                rows.append(
                    {
                        "nudo_id": item["nudo"],
                        "nombre_ree": item["title"],
                        "tension_kv": kv,
                        "lon": lon,
                        "lat": lat,
                    }
                )
    columns = ["nudo_id", "nombre_ree", "tension_kv", "lon", "lat"]
    return pd.DataFrame(rows, columns=columns).drop_duplicates().sort_values(
        ["tension_kv", "nombre_ree"]
    )


def get_esios_province_name(province: str) -> str:
    """Resuelve el nombre del usuario contra los valores del campo provincia."""
    aliases = {
        "BALEARES": "ISLAS BALEARES",
        "ILLES BALEARS": "ISLAS BALEARES",
        "CORUNA": "A CORUNA",
        "LA CORUNA": "A CORUNA",
        "VIZCAYA": "BIZKAIA",
        "GUIPUZCOA": "GIPUZKOA",
        "ALACANT": "ALICANTE",
        "CASTELLO": "CASTELLON",
        "LAS PALMAS DE GRAN CANARIA": "LAS PALMAS",
        "SANTA CRUZ TENERIFE": "SANTA CRUZ DE TENERIFE",
    }
    response = http_json(
        ESIOS_LAYER_URL,
        {
            "where": "1=1",
            "outFields": "provincia",
            "returnGeometry": "false",
            "returnDistinctValues": "true",
            "orderByFields": "provincia",
            "f": "json",
        },
    )
    values = [
        feature.get("attributes", {}).get("provincia")
        for feature in response.get("features", [])
    ]
    values = [value for value in values if value]
    requested = aliases.get(normalize(province), normalize(province))
    matches = [value for value in values if normalize(value) == requested]
    if len(matches) == 1:
        return matches[0]
    raise RuntimeError(
        f"ESIOS does not contain an unambiguous province for '{province}'. "
        "Check the spelling or inspect the distinct values in the province field."
    )


def get_esios_installations(province: str) -> pd.DataFrame:
    """Descarga los registros que ESIOS asigna a la provincia solicitada."""
    source_province = get_esios_province_name(province)
    escaped_province = source_province.replace("'", "''")
    rows: list[dict] = []
    offset = 0
    page_size = 2000

    while True:
        response = http_json(
            ESIOS_LAYER_URL,
            {
                "where": f"provincia='{escaped_province}'",
                "outFields": (
                    "objectid,tecnologia,descripcion,municipio,provincia,mw,numero,minetur,fecha_mod"
                ),
                "returnGeometry": "true",
                "outSR": 4326,
                "resultOffset": offset,
                "resultRecordCount": page_size,
                "orderByFields": "objectid",
                "f": "geojson",
            },
        )
        features = response.get("features", [])
        for feature in features:
            geometry = feature.get("geometry") or {}
            coordinates = geometry.get("coordinates") or []
            if geometry.get("type") != "Point" or len(coordinates) < 2:
                continue
            lon, lat = float(coordinates[0]), float(coordinates[1])
            props = feature.get("properties", {})
            technology = normalize(props.get("tecnologia", ""))
            if technology not in {"EOLICA", "FOTOVOLTAICA"}:
                continue
            rows.append(
                {
                    "objectid": props.get("objectid"),
                    "tecnologia": "Eólica" if technology == "EOLICA" else "Fotovoltaica",
                    "descripcion": props.get("descripcion") or "",
                    "municipio": props.get("municipio") or "",
                    "provincia_fuente": props.get("provincia") or "",
                    "mw": float(props.get("mw") or 0),
                    "numero_instalaciones": int(props.get("numero") or 1),
                    "codigo_minetur": props.get("minetur") or "",
                    "fecha_mod_ms": props.get("fecha_mod"),
                    "lon": lon,
                    "lat": lat,
                }
            )
        if len(features) < page_size:
            break
        offset += page_size

    columns = [
        "objectid",
        "tecnologia",
        "descripcion",
        "municipio",
        "provincia_fuente",
        "mw",
        "numero_instalaciones",
        "codigo_minetur",
        "fecha_mod_ms",
        "lon",
        "lat",
    ]
    return pd.DataFrame(rows, columns=columns).drop_duplicates(subset=["objectid"])


def add_boundary(fig: go.Figure, boundary: dict) -> None:
    for ring in exteriors(boundary):
        simple = rdp(ring)
        fig.add_trace(
            go.Scatter(
                x=[point[0] for point in simple],
                y=[point[1] for point in simple],
                mode="lines",
                line=dict(color=MID, width=2),
                fill="toself",
                fillcolor=LIGHT,
                hoverinfo="skip",
                showlegend=False,
            )
        )


def style_map(fig: go.Figure, boundary: dict, title: str, subtitle: str, source: str) -> None:
    xmin, ymin, xmax, ymax = geometry_bbox(boundary)
    xpad = max((xmax - xmin) * 0.07, 0.05)
    ypad = max((ymax - ymin) * 0.07, 0.05)
    fig.update_xaxes(visible=False, range=[xmin - xpad, xmax + xpad], constrain="domain")
    fig.update_yaxes(
        visible=False,
        range=[ymin - ypad, ymax + ypad],
        scaleanchor="x",
        scaleratio=1,
    )
    fig.update_layout(
        width=1080,
        height=1080,
        paper_bgcolor="white",
        plot_bgcolor="white",
        margin=dict(l=55, r=55, t=175, b=155),
        font=dict(family="Arial", color=TEXT, size=19),
        title=dict(
            text=f"<b>{title}</b><br><span style='font-size:20px;color:#5E6C76'>{subtitle}</span>",
            x=0.05,
            y=0.965,
            xanchor="left",
            yanchor="top",
            font=dict(size=35, color=NAVY),
        ),
        legend=dict(
            orientation="h",
            x=0.5,
            y=-0.06,
            xanchor="center",
            font=dict(size=18),
            itemsizing="constant",
        ),
        annotations=[
            dict(
                x=0,
                y=-0.16,
                xref="paper",
                yref="paper",
                text=source,
                showarrow=False,
                xanchor="left",
                align="left",
                font=dict(size=14, color="#667783"),
            )
        ],
    )


def chart_nodes(
    province: str,
    boundary: dict,
    nodes: pd.DataFrame,
    highlighted: list[str],
) -> go.Figure:
    fig = go.Figure()
    add_boundary(fig, boundary)
    for kv, color, size in [(220, BLUE, 12), (400, RED, 19)]:
        data = nodes[nodes["tension_kv"] == kv]
        fig.add_trace(
            go.Scatter(
                x=data["lon"],
                y=data["lat"],
                mode="markers",
                name=f"{kv} kV",
                marker=dict(size=size, color=color, line=dict(color="white", width=1.2)),
                text=data["nombre_ree"],
                customdata=data["nudo_id"],
                hovertemplate="%{text}<br>ID REE: %{customdata}<extra></extra>",
            )
        )

    if highlighted:
        wanted = {normalize(value) for value in highlighted}
        selected = nodes[nodes["nombre_ree"].map(normalize).isin(wanted)]
        if not selected.empty:
            label_positions = [
                "top left",
                "bottom right",
                "top right",
                "bottom left",
            ]
            fig.add_trace(
                go.Scatter(
                    x=selected["lon"],
                    y=selected["lat"],
                    mode="markers+text",
                    name="Highlighted",
                    marker=dict(
                        size=31,
                        symbol="circle-open",
                        color=HIGHLIGHT,
                        line=dict(color=HIGHLIGHT, width=4),
                    ),
                    text=selected["nombre_ree"].str.title(),
                    textposition=[
                        label_positions[index % len(label_positions)]
                        for index in range(len(selected))
                    ],
                    textfont=dict(size=14, color=TEXT),
                    hovertemplate="%{text}<extra></extra>",
                )
            )
        missing = wanted - set(selected["nombre_ree"].map(normalize))
        if missing:
            print("Warning: these nodes were not found in the province:", ", ".join(sorted(missing)))

    count_220 = int((nodes["tension_kv"] == 220).sum())
    count_400 = int((nodes["tension_kv"] == 400).sum())
    style_map(
        fig,
        boundary,
        f"Transmission grid in {province}",
        f"{count_220} nodes at 220 kV · {count_400} nodes at 400 kV",
        "Source: Red Eléctrica getnodes endpoints; boundaries: Nominatim/OpenStreetMap.",
    )
    return fig


def chart_installations(
    province: str,
    boundary: dict,
    installations: pd.DataFrame,
) -> tuple[go.Figure, pd.DataFrame]:
    fig = go.Figure()
    add_boundary(fig, boundary)
    specs = {
        "Eólica": (GREEN, "circle"),
        "Fotovoltaica": (SOLAR, "diamond"),
    }
    display_names = {"Eólica": "Wind", "Fotovoltaica": "Solar PV"}
    for technology, (color, symbol) in specs.items():
        data = installations[installations["tecnologia"] == technology].copy()
        display_name = display_names[technology]
        sizes = data["mw"].clip(lower=0).map(lambda value: min(34, max(7, 6 + 5 * math.sqrt(value))))
        custom = list(
            zip(
                data["descripcion"],
                data["municipio"],
                data["numero_instalaciones"],
                data["mw"],
            )
        )
        fig.add_trace(
            go.Scatter(
                x=data["lon"],
                y=data["lat"],
                mode="markers",
                name=display_name,
                marker=dict(
                    size=sizes,
                    color=color,
                    symbol=symbol,
                    opacity=0.68,
                    line=dict(color="white", width=0.7),
                ),
                customdata=custom,
                hovertemplate=(
                    "<b>%{customdata[0]}</b><br>%{customdata[1]}<br>"
                    f"{display_name}<br>%{{customdata[3]:.3f}} MW<br>"
                    "%{customdata[2]} installation(s)<extra></extra>"
                ),
            )
        )

    if installations.empty:
        summary = pd.DataFrame(
            {
                "tecnologia": ["Eólica", "Fotovoltaica"],
                "potencia_mw": [0.0, 0.0],
                "instalaciones": [0, 0],
                "registros_cartograficos": [0, 0],
            }
        )
    else:
        summary = (
            installations.groupby("tecnologia", as_index=False)
            .agg(
                potencia_mw=("mw", "sum"),
                instalaciones=("numero_instalaciones", "sum"),
                registros_cartograficos=("objectid", "size"),
            )
            .set_index("tecnologia")
            .reindex(["Eólica", "Fotovoltaica"], fill_value=0)
            .reset_index()
        )

    wind = summary[summary["tecnologia"] == "Eólica"].iloc[0]
    solar = summary[summary["tecnologia"] == "Fotovoltaica"].iloc[0]
    style_map(
        fig,
        boundary,
        f"Wind and solar PV in {province}",
        (
            f"Wind: {wind['potencia_mw']:,.0f} MW · {int(wind['instalaciones'])} installations  |  "
            f"Solar PV: {solar['potencia_mw']:,.1f} MW · {int(solar['instalaciones'])} installations"
        ),
        "Source: ESIOS/REE public layer, May 2025; boundaries: Nominatim/OpenStreetMap.",
    )
    return fig, summary


def save_figure(fig: go.Figure, path_stem: Path, make_png: bool) -> None:
    fig.write_html(
        path_stem.with_suffix(".html"),
        include_plotlyjs="cdn",
        config={"displaylogo": False, "responsive": True},
    )
    if make_png:
        try:
            fig.write_image(path_stem.with_suffix(".png"), width=1080, height=1080, scale=1)
        except Exception as exc:  # HTML and CSV outputs remain useful.
            print(f"Warning: PNG export failed ({exc}). The interactive HTML was preserved.")


def process_province(
    province: str,
    output_root: Path,
    cache_dir: Path,
    highlighted: list[str],
    make_png: bool,
) -> None:
    province_dir = output_root / slugify(province)
    province_dir.mkdir(parents=True, exist_ok=True)
    print(f"Processing {province}...")

    boundary = get_province_boundary(province, cache_dir)
    nodes = get_ree_nodes(boundary)
    installations = get_esios_installations(province)

    nodes.to_csv(province_dir / "ree_nodes_220_400.csv", index=False, encoding="utf-8-sig")
    installations.to_csv(
        province_dir / "wind_solar_installations.csv", index=False, encoding="utf-8-sig"
    )

    node_figure = chart_nodes(province, boundary, nodes, highlighted)
    installation_figure, summary = chart_installations(province, boundary, installations)
    summary.rename(columns={
        "tecnologia": "technology",
        "potencia_mw": "capacity_mw",
        "instalaciones": "installations",
        "registros_cartograficos": "map_records",
    }).to_csv(province_dir / "installation_summary.csv", index=False, encoding="utf-8-sig")

    save_figure(node_figure, province_dir / "01_transmission_nodes_220_400", make_png)
    save_figure(
        installation_figure,
        province_dir / "02_wind_solar_installations",
        make_png,
    )
    print(f"Done: {province_dir.resolve()}")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Generate provincial power maps with public REE/ESIOS data."
    )
    parser.add_argument(
        "--province",
        dest="province",
        action="append",
        required=True,
        help="Spanish province. Repeat as needed: --province Lugo --province Lleida",
    )
    parser.add_argument(
        "--highlight",
        dest="highlight",
        action="append",
        default=[],
        help='Exact REE node name to highlight, for example: --highlight "MANGRANERS 220"',
    )
    parser.add_argument(
        "--output",
        dest="output",
        type=Path,
        default=Path("provincial_outputs"),
        help="Output directory (default: provincial_outputs).",
    )
    parser.add_argument(
        "--html-only",
        dest="html_only",
        action="store_true",
        help="Skip PNG export, avoiding the Chrome/Kaleido dependency.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    output_root = args.output.resolve()
    cache_dir = output_root / "boundary_cache"
    output_root.mkdir(parents=True, exist_ok=True)
    cache_dir.mkdir(parents=True, exist_ok=True)
    for province in args.province:
        process_province(
            province.strip(),
            output_root,
            cache_dir,
            args.highlight,
            make_png=not args.html_only,
        )


if __name__ == "__main__":
    main()
