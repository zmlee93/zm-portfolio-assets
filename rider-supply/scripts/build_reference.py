"""One-off: join HDB carpark info (SVY21) with live motorcycle-lot list and planning areas.

Usage: python build_reference.py <hdb_cp_info.csv> <planning_area.geojson> <live_snapshot.json> <out.csv>
"""
import csv, json, re, sys
from pyproj import Transformer
from shapely.geometry import shape, Point

info_csv, pa_path, snap_path, out_path = sys.argv[1:5]
tf = Transformer.from_crs("EPSG:3414", "EPSG:4326", always_xy=True)

pas = []
for f in json.load(open(pa_path))["features"]:
    desc = f["properties"].get("Description", "")
    name = f["properties"].get("PLN_AREA_N") or (re.search(r"<th>PLN_AREA_N</th>\s*<td>([^<]+)</td>", desc) or [None, "?"])[1]
    region = f["properties"].get("REGION_N") or (re.search(r"<th>REGION_N</th>\s*<td>([^<]+)</td>", desc) or [None, "?"])[1]
    pas.append((name, region, shape(f["geometry"])))

snap = json.load(open(snap_path))["items"][0]["carpark_data"]
moto = {}
for cp in snap:
    for i in cp["carpark_info"]:
        if i["lot_type"] == "Y":
            moto[cp["carpark_number"]] = int(i["total_lots"])

rows = []
for r in csv.DictReader(open(info_csv)):
    if r["car_park_no"] not in moto:
        continue
    lon, lat = tf.transform(float(r["x_coord"]), float(r["y_coord"]))
    pt = Point(lon, lat)
    pa = next(((n, g) for n, g, s in pas if s.contains(pt)), ("UNKNOWN", "UNKNOWN"))
    rows.append({"carpark_number": r["car_park_no"], "address": r["address"],
                 "lat": round(lat, 6), "lon": round(lon, 6),
                 "planning_area": pa[0], "region": pa[1],
                 "car_park_type": r["car_park_type"], "moto_lots": moto[r["car_park_no"]]})

missing = sorted(set(moto) - {r["carpark_number"] for r in rows})
with open(out_path, "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0]))
    w.writeheader(); w.writerows(sorted(rows, key=lambda x: (x["planning_area"], x["carpark_number"])))
print(f"geocoded {len(rows)} of {len(moto)} motorcycle-lot carparks; missing from info file: {missing}")
