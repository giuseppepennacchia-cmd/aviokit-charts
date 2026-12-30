# AvioKit charts

FAA VFR sectional charts, converted into map tiles that work offline.

- **Source:** [FAA Aeronautical Information Services, VFR raster charts](https://www.faa.gov/air_traffic/flight_info/aeronav/digital_products/vfr/). FAA digital products are in the public domain ([FAA FAQ](https://www.faa.gov/air_traffic/flight_info/aeronav/faq)). The FAA has not reviewed or endorsed this conversion.
- **What changes:** each sheet is cut along its printed frame, so legend and margins are left out, and is redrawn in the Web Mercator projection. Every symbol inside the frame stays. The legend is in the [FAA Aeronautical Chart Users' Guide](https://www.faa.gov/air_traffic/flight_info/aeronav/digital_products/aero_guide/).
- **For study only. Not for navigation.** Always use the current official charts.

Files are in [Releases](../../releases), one per sheet, with `index.json` describing editions and coverage. A new edition comes out every 56 days.
