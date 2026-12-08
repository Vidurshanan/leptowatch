import ee
import json
import datetime as dt
import pandas as pd
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GEO = ROOT / "data" / "moh" / "moh_boundaries.geojson"
OUT = ROOT / "data" / "staging" / "model_experiments" / "moh_soil_mask_diagnostic.csv"

ee.Initialize(project="leptowatch")

ids = {"OO0cZbYlEdR", "fsTYrFe9YVc", "pNZ0dcJqalQ"}
gj = json.loads(GEO.read_text())
features = [f for f in gj["features"] if f["properties"]["id"] in ids]

if len(features) != 3:
    raise RuntimeError(f"Expected 3 geometries, found {len(features)}")

fc = ee.FeatureCollection([
    ee.Feature(ee.Geometry(f["geometry"]), {
        "id": f["properties"]["id"],
        "moh": f["properties"]["moh"]
    })
    for f in features
])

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
cl_mean = cl.mean()
cl_std = cl.reduce(ee.Reducer.stdDev())

z = now.subtract(cl_mean).divide(
    cl_std.max(0.005)
).rename("soil_anom_z")

mask_image = (
    now.mask().rename("recent_valid")
    .addBands(cl_mean.mask().rename("climatology_mean_valid"))
    .addBands(cl_std.mask().rename("climatology_std_valid"))
    .addBands(z.mask().rename("anomaly_valid"))
)

result = mask_image.reduceRegions(
    collection=fc,
    reducer=ee.Reducer.mean().combine(
        reducer2=ee.Reducer.count(),
        sharedInputs=True
    ),
    scale=1000,
    tileScale=4
).getInfo()

rows = [f["properties"] for f in result["features"]]
df = pd.DataFrame(rows)

OUT.parent.mkdir(parents=True, exist_ok=True)
df.to_csv(OUT, index=False)

print("Date window:", start, "to", end)
print("Raw Earth Engine properties:")
for row in rows:
    print(row)

print("Saved:", OUT)
