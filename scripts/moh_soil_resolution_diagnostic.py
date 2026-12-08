import ee
import json
import datetime as dt
import pandas as pd
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GEO = ROOT / "data" / "moh" / "moh_boundaries.geojson"
OUT = ROOT / "data" / "staging" / "model_experiments" / "moh_soil_resolution_diagnostic.csv"

ee.Initialize(project="leptowatch")

ids = {
    "pNZ0dcJqalQ", "qNGLOfXZThb", "OO0cZbYlEdR",
    "fsTYrFe9YVc", "DG41rnZYPeU", "NHc3sUkDfi4",
    "xBKtNwBGmWU", "KVvJws5Z2B9", "zC6jLPIMLbV",
    "UVng4rVuvuJ", "sPvhkCq3kgD", "V2eCH6XbRQ5"
}

gj = json.loads(GEO.read_text())
features = [f for f in gj["features"] if f["properties"]["id"] in ids]

if len(features) != 12:
    raise RuntimeError(f"Expected 12 MOH geometries, found {len(features)}")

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
    clim.append(
        sm.filterDate(str(s), str(s + (end - start))).mean()
    )

cl = ee.ImageCollection(clim)
z = now.subtract(cl.mean()).divide(
    cl.reduce(ee.Reducer.stdDev()).max(0.005)
).rename("soil_anom_z")

results = []

for scale in (11132, 1000):
    print(f"Testing resolution: {scale} metres")

    image = z.addBands(
        z.mask().rename("valid_mask")
    )

    result = image.reduceRegions(
        collection=fc,
        reducer=ee.Reducer.mean().combine(
            reducer2=ee.Reducer.count(),
            sharedInputs=True
        ),
        scale=scale,
        tileScale=4
    ).getInfo()

    print("RAW EARTH ENGINE PROPERTIES:", result["features"][0]["properties"])

    for f in result["features"]:
        p = f["properties"]
        results.append({
            "id": p["id"],
            "moh": p["moh"],
            "scale_m": scale,
            "soil_anom_z": p.get("soil_anom_z_mean"),
            "soil_pixel_count": p.get("soil_anom_z_count"),
            "mask_pixel_count": p.get("valid_mask_count"),
            "valid_pixel_fraction": p.get("valid_mask_mean")
        })

df = pd.DataFrame(results)
OUT.parent.mkdir(parents=True, exist_ok=True)
df.to_csv(OUT, index=False)

print(df.to_string(index=False))
print("Saved:", OUT)


