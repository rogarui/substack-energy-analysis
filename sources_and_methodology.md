# Sources and methodology

## Transmission network and access

- REE 220 kV nodes: https://www.ree.es/es/access_grid/getnodes?vol=220&group=GI
- REE 400 kV nodes: https://www.ree.es/es/access_grid/getnodes?vol=400&group=GI
- REE access-capacity portal: https://www.ree.es/es/clientes/generador/acceso-conexion/conoce-la-capacidad-de-acceso
- Capacity workbook used: `2026_08_03_GRT_generacion.xlsx`, `Ficha Capacidades` sheet.

The node endpoints return locations across Spain. Points are clipped to the relevant administrative boundary. Access capacity is analysed by **node–voltage record** using the `MPE RdT [MW]` field for direct transmission connection.

A zero value is not a curtailment metric and does not prove that every possible access route is closed. One physical location may appear at multiple voltages. Positive margins at different nodes must not automatically be added because nodes can share limiting zonal or grid elements.

## Geography

- Nominatim: https://nominatim.openstreetmap.org/
- OpenStreetMap attribution: https://www.openstreetmap.org/copyright

Administrative boundaries are used for spatial clipping and display. The provincial generator caches each new boundary and pauses between Nominatim requests.

## Generation

- REData API documentation: https://www.ree.es/es/datos/apidatos
- Galicia query: https://apidatos.ree.es/es/datos/generacion/estructura-generacion?start_date=2026-01-01T00:00&end_date=2026-07-31T23:59&time_trunc=month&geo_trunc=electric_system&geo_limit=ccaa&geo_ids=17
- Catalonia query: https://apidatos.ree.es/es/datos/generacion/estructura-generacion?start_date=2026-01-01T00:00&end_date=2026-07-31T23:59&time_trunc=month&geo_trunc=electric_system&geo_limit=ccaa&geo_ids=9

Monthly provisional generation is summed from 1 January to 31 July 2026. Shares are calculated over each region’s total generation. The chart represents energy generated, not installed power.

## Wind and solar installations

- ESIOS solar map: https://www.esios.ree.es/es/mapas-de-interes/mapa-instalaciones-fotovoltaicas
- ESIOS wind map: https://www.esios.ree.es/es/mapas-de-interes/mapa-instalaciones-eolicas
- Public FeatureServer layer: https://georedservices.ree.es/arcgis_ags2/rest/services/Hosted/ESIOS_2025052209/FeatureServer/0

The layer is dated May 2025. The analysis uses technology, coordinates, MW, municipality, province, ministerial code and the source installation-count field. One cartographic record can aggregate several installations.

## Batteries

- REE application-status viewer: https://www.ree.es/es/clientes/titular-de-almacenamiento/acceso-conexion/conoce-el-estado-de-las-solicitudes
- Cut-off: 31 July 2026.
- Filter: `Generation > Autonomous Community > Galicia/Catalonia > Batteries`.

Transmission and distribution are added for `Permitted` and `In progress`. These values describe administrative access status, not operating assets or storage duration in MWh.

## Catalan nuclear schedule

- Enresa national inventory: https://www.enresa.es/actividades-y-proyectos/inventario-nacional/
- 7th General Radioactive Waste Plan: https://www.enresa.es/documentos/ES_7-plan-general-residuos-radiactivos_.pdf
- ANAV installed capacity: https://www.anav.es/app/uploads/2016/05/ANAV_CAST.pdf

The dates are the current official reference scenario: Ascó I in October 2030, Ascó II in September 2032 and Vandellós II in February 2035. They are presented as a planning assumption rather than an unchangeable outcome.

## Data cuts

- Generation: 1 January–31 July 2026.
- Battery applications: 31 July 2026.
- Access capacity: 3 August 2026 publication.
- Network nodes and boundaries: August 2026 consultation.
- Wind and solar installations: May 2025 layer.
