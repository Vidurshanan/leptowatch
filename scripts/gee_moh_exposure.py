"""MOH-area exposure inputs from Google Earth Engine (proposal Sections 4, 5.2 and 7.3).

    pip install earthengine-api
    earthengine authenticate            # once, with the team's registered Earth Engine project
    python scripts/gee_moh_exposure.py --project YOUR_EE_PROJECT [--weeks 4] [--out PATH]
    python scripts/gee_moh_exposure.py --project YOUR_EE_PROJECT --diagnose     # read-only: why soil is missing

Small coastal or lagoon-side MOH areas can contain no land cell of ERA5-Land's ~11 km grid (water cells are
masked), so soil_anom_z is empty there. The export also writes soil_anom_z_nearby (mean of the valid cells
within --near-km of the area) and era5_land_cells (how many valid cells fall inside); the API uses the area's own
value first, then the nearby value, then the district value, and shows which one per row.

For each of the 344 official MOH areas (data/moh/moh_boundaries.geojson) it computes, on Google's servers:
  * cropland_ha            ESA WorldCover 10 m v200, class 40 (the cropland-based paddy proxy)
  * population             WorldPop 100 m, 2020
  * pop_on_cropland        population in 100 m cells that contain cropland, weighted by the cropland share
  * soil_anom_z            ERA5-Land topsoil moisture (layer 1) over the last --weeks weeks, as standard
                           deviations from the same weeks of 2015-2024 (as-of: only data already published)
and writes data/moh/moh_exposure.csv. The API then ranks MOH areas inside a district by
pop_on_cropland x wetness, and labels it an exposure ranking, not a case forecast for each MOH area.
Static layers only need running once; re-run weekly for fresh wetness.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
GEO = ROOT / "data" / "moh" / "moh_boundaries.geojson"
OUT = ROOT / "data" / "moh" / "moh_exposure.csv"


def main() -> None:
    import ee

    ap = argparse.ArgumentParser()
    ap.add_argument("--project", required=True)
    ap.add_argument("--weeks", type=int, default=4)
    ap.add_argument("--out", default=str(OUT), help="output CSV (use a new name to keep an earlier export)")
    ap.add_argument("--near-km", type=float, default=15.0)
    ap.add_argument("--diagnose", action="store_true", help="print valid ERA5-Land cells per MOH area with no soil value; write nothing")
    a = ap.parse_args()
    ee.Initialize(project=a.project)
    gj = json.loads(GEO.read_text())
    feats = [ee.Feature(ee.Geometry(f["geometry"]), {"id": f["properties"]["id"]}) for f in gj["features"]]
    fc = ee.FeatureCollection(feats)

    crop = ee.ImageCollection("ESA/WorldCover/v200").first().eq(40)
    pop = ee.ImageCollection("WorldPop/GP/100m/pop").filter(ee.Filter.eq("country", "LKA")).filter(ee.Filter.eq("year", 2020)).first()
    crop_share = crop.reduceResolution(ee.Reducer.mean(), maxPixels=1024).reproject(pop.projection())
    img = ee.Image.cat([crop.multiply(ee.Image.pixelArea()).divide(1e4).rename("cropland_ha"),
                        pop.rename("population"), pop.multiply(crop_share).rename("pop_on_cropland")])
    static = img.reduceRegions(fc, ee.Reducer.sum(), scale=100, tileScale=4).getInfo()

    end = dt.date.today() - dt.timedelta(days=7)            # ERA5-Land daily aggregates arrive about a week late
    start = end - dt.timedelta(weeks=a.weeks)
    sm = ee.ImageCollection("ECMWF/ERA5_LAND/DAILY_AGGR").select("volumetric_soil_water_layer_1")
    now = sm.filterDate(str(start), str(end)).mean()
    clim = []
    for y in range(2015, 2025):
        s = start.replace(year=y) if not (start.month == 2 and start.day == 29) else start.replace(year=y, day=28)
        clim.append(sm.filterDate(str(s), str(s + (end - start))).mean())
    cl = ee.ImageCollection(clim)
    z = now.subtract(cl.mean()).divide(cl.reduce(ee.Reducer.stdDev()).max(0.005)).rename("soil_anom_z")
    wet = z.reduceRegions(fc, ee.Reducer.mean(), scale=11132, tileScale=4).getInfo()
    cells = z.reduceRegions(fc, ee.Reducer.count(), scale=11132, tileScale=4).getInfo()
    ncell = {f["properties"]["id"]: f["properties"].get("count", 0) for f in cells["features"]}
    zn = z.unmask(z.focalMean(a.near_km * 1000, "circle", "meters")).rename("soil_anom_z_nearby")
    near = zn.reduceRegions(fc, ee.Reducer.mean(), scale=11132, tileScale=4).getInfo()
    nearv = {f["properties"]["id"]: f["properties"].get("mean") for f in near["features"]}
    if a.diagnose:
        props = {f["properties"]["id"]: f["properties"] for f in gj["features"]}
        miss = [f["properties"]["id"] for f in wet["features"] if f["properties"].get("mean") is None]
        print(f"{len(miss)} MOH areas without an ERA5-Land soil value:")
        for i in miss:
            pr = props[i]
            print(f"  {pr['moh']:<32} {pr['rdhs']:<12} area {pr['area_km2']:>7} km2  valid ERA5-Land cells inside: {ncell.get(i, 0)}  "
                  f"nearby value: {nearv.get(i)}")
        return

    rows = {f["properties"]["id"]: dict(f["properties"]) for f in static["features"]}
    for f in wet["features"]:
        i = f["properties"]["id"]
        rows[i]["soil_anom_z"] = f["properties"].get("mean")
        rows[i]["soil_anom_z_nearby"] = nearv.get(i)
        rows[i]["era5_land_cells"] = ncell.get(i, 0)
    props = {f["properties"]["id"]: f["properties"] for f in gj["features"]}
    df = pd.DataFrame([{**{k: props[i][k] for k in ("id", "moh", "rdhs", "area_km2")}, **r} for i, r in rows.items()])
    df["wetness_window"] = f"{start} to {end}"
    df["computed_at"] = dt.datetime.now().isoformat(timespec="seconds")
    out = Path(a.out)
    df.to_csv(out, index=False)
    print(df.sort_values("pop_on_cropland", ascending=False).head(15).to_string(index=False))
    print("saved", out)


if __name__ == "__main__":
    main()
