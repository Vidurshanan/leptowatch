import ee
import json
import datetime as dt
import pandas as pd
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GEO = ROOT / "data" / "moh" / "moh_boundaries.geojson"
OUT = ROOT / "data" / "staging" / "model_experiments" / "moh_soil_buffer_diagnostic.csv"

ee.Initialize(project="leptowatch")

ids = {"OO0cZbYlEdR", "fsTYrFe9YVc", "pNZ0dcJqalQ"}
gj = json.loads(GEO.read_text())
features = [f for f in gj["features"] if f["properties"]["id"] in ids]

if len(features) != 3:
    raise RuntimeError(f"Expected 3 geometries, found {len(features)}")

end = dt.date.today() - dt.timedelta(days=7)
start = end - dt.timedelta(weeks=4)

sm = ee.ImageCollection(
    "ECMWF/ERA5_LAND/DAILY_AGGR"
).select("volumetric_soil_water_layer_1")

now = sm.filterDate(str(start), str(end)).mean()

clim = []
for y in range(2015, 2025):
    s = start.replace(year=y)
    clim.append(sm.filterDate(
        str(s), str(s + (end - start))
    ).mean())

cl = ee.ImageCollection(clim)
z = now.subtract(cl.mean()).divide(
    cl.reduce(ee.Reducer.stdDev()).max(0.005)
).rename("soil_anom_z")

rows = []

for buffer_m in (0, 2000, 5000):
    buffered_features = []

    for f in features:
        geom = ee.Geometry(f["geometry"])
        if buffer_m:
            geom = geom.buffer(buffer_m)

        buffered_features.append(
            ee.Feature(geom, {
                "id": f["properties"]["id"],
                "moh": f["properties"]["moh"],
                "buffer_m": buffer_m
            })
        )

    fc = ee.FeatureCollection(buffered_features)

    result = z.addBands(
        z.mask().rename("valid_mask")
    ).reduceRegions(
        collection=fc,
        reducer=ee.Reducer.mean().combine(
            reducer2=ee.Reducer.count(),
            sharedInputs=True
        ),
        scale=1000,
        tileScale=4
    ).getInfo()

    for f in result["features"]:
        p = f["properties"]
        rows.append({
            "moh": p["moh"],
            "buffer_m": p["buffer_m"],
            "soil_anom_z": p.get("soil_anom_z_mean"),
            "soil_pixel_count": p.get("soil_anom_z_count"),
            "valid_pixel_fraction": p.get("valid_mask_mean")
        })

df = pd.DataFrame(rows)
OUT.parent.mkdir(parents=True, exist_ok=True)
df.to_csv(OUT, index=False)

print("Date window:", start, "to", end)
print(df.to_string(index=False))
print("Saved:", OUT)
