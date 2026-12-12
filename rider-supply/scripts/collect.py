"""Snapshot HDB motorcycle-lot availability and NEA 5-min rainfall into daily CSVs.

Runs from GitHub Actions every ~10 min. Standard library only.
Output (Singapore dates):
  data/hdb_moto/YYYY-MM-DD.csv   fetched_at,carpark_number,update_datetime,total_lots,lots_available
  data/rainfall/YYYY-MM-DD.csv   fetched_at,station_id,reading_ts,rain_mm
  reference/rain_stations.csv    station_id,name,lat,lon   (rewritten each run; stations change)
"""
import csv, json, os, sys, time, urllib.request
from datetime import datetime, timedelta, timezone

SGT = timezone(timedelta(hours=8))
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
CARPARK_URL = "https://api.data.gov.sg/v1/transport/carpark-availability"
RAIN_URL = "https://api-open.data.gov.sg/v2/real-time/api/rainfall"


def fetch(url, tries=4):
    for n in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "rider-supply-collector/1.0"})
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.load(r)
        except Exception as e:  # network/5xx: back off and retry
            if n == tries - 1:
                raise
            print(f"retry {n+1} for {url}: {e}", file=sys.stderr)
            time.sleep(2 ** (n + 1))


def append(path, header, rows):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    new = not os.path.exists(path)
    with open(path, "a", newline="") as f:
        w = csv.writer(f)
        if new:
            w.writerow(header)
        w.writerows(rows)


def main():
    now = datetime.now(SGT)
    stamp, day = now.isoformat(timespec="seconds"), now.strftime("%Y-%m-%d")
    failures = 0

    try:
        item = fetch(CARPARK_URL)["items"][0]
        rows = [(stamp, cp["carpark_number"], cp["update_datetime"], i["total_lots"], i["lots_available"])
                for cp in item["carpark_data"] for i in cp["carpark_info"] if i["lot_type"] == "Y"]
        append(f"{ROOT}/data/hdb_moto/{day}.csv",
               ["fetched_at", "carpark_number", "update_datetime", "total_lots", "lots_available"], rows)
        print(f"carparks: {len(rows)} motorcycle-lot rows")
    except Exception as e:
        failures += 1
        print(f"carpark fetch failed: {e}", file=sys.stderr)

    try:
        d = fetch(RAIN_URL)["data"]
        rd = d["readings"][0]
        rows = [(stamp, x["stationId"], rd["timestamp"], x["value"]) for x in rd["data"]]
        append(f"{ROOT}/data/rainfall/{day}.csv", ["fetched_at", "station_id", "reading_ts", "rain_mm"], rows)
        with open(f"{ROOT}/reference/rain_stations.csv", "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["station_id", "name", "lat", "lon"])
            w.writerows((s["id"], s["name"], s["location"]["latitude"], s["location"]["longitude"]) for s in d["stations"])
        print(f"rainfall: {len(rows)} station readings at {rd['timestamp']}")
    except Exception as e:
        failures += 1
        print(f"rainfall fetch failed: {e}", file=sys.stderr)

    sys.exit(1 if failures == 2 else 0)


if __name__ == "__main__":
    main()
