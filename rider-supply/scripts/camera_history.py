"""Historical LTA traffic-camera motorcycle counts (archive ends 29 Jun 2026).

For each requested timestamp: ask data.gov.sg which frames were live, download the
full-HD frames, run a pretrained YOLO detector on 2x2 overlapping tiles, and keep
only numbers. Images are never written to the repo.

Outputs (one pair of files per day, appended, resumable):
  <out>/frames_YYYY-MM-DD.csv  one row per camera frame: counts by class
  <out>/moto_YYYY-MM-DD.csv    one row per motorcycle/bicycle box (size + position,
                               so a per-camera near-field zone can be applied later)
Optional --crops DIR saves motorcycle crops locally for later delivery-box labelling.

Usage:
  python camera_history.py --start 2026-05-18 --end 2026-05-24 \
      --slots 10:00,11:30,12:00,12:30,13:00,15:00,17:00,18:00,18:30,19:00,19:30,20:00,21:30 \
      --model yolo11s.pt --out rider-supply/data/camera_history
"""
import argparse, csv, io, json, os, sys, time, urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta

from PIL import Image
from ultralytics import YOLO

API = "https://api.data.gov.sg/v1/transport/traffic-images?date_time={}"
VEH = {1: "bicycle", 2: "car", 3: "motorcycle", 5: "bus", 7: "truck"}
SMALL = {1, 3}  # classes stored box-by-box
TILES, OVERLAP = 2, 120


def get(url, tries=4, raw=False):
    for n in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "rider-supply-research/1.0"})
            with urllib.request.urlopen(req, timeout=40) as r:
                b = r.read()
                return b if raw else json.loads(b)
        except Exception as e:
            if n == tries - 1:
                raise
            time.sleep(2 ** (n + 1))
            print(f"  retry {n+1}: {e}", file=sys.stderr)


def tiles(im):
    W, H = im.size
    tw, th = W // TILES, H // TILES
    for i in range(TILES):
        for j in range(TILES):
            x0, y0 = max(0, i * tw - OVERLAP), max(0, j * th - OVERLAP)
            yield im.crop((x0, y0, min(W, (i + 1) * tw + OVERLAP), min(H, (j + 1) * th + OVERLAP))), x0, y0


def iou(a, b):
    ix = max(0, min(a[2], b[2]) - max(a[0], b[0])); iy = max(0, min(a[3], b[3]) - max(a[1], b[1]))
    inter = ix * iy
    return inter / ((a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter + 1e-9)


def detect(model, im, conf):
    parts = list(tiles(im))
    res = model.predict([p[0] for p in parts], imgsz=1280, conf=conf, classes=list(VEH), verbose=False)
    dets = []
    for r, (_, x0, y0) in zip(res, parts):
        for c, p, b in zip(r.boxes.cls.tolist(), r.boxes.conf.tolist(), r.boxes.xyxy.tolist()):
            dets.append((int(c), p, [b[0] + x0, b[1] + y0, b[2] + x0, b[3] + y0]))
    dets.sort(key=lambda d: -d[1])  # merge duplicates from tile overlap
    keep = []
    for d in dets:
        if all(not (k[0] == d[0] and iou(k[2], d[2]) > 0.4) for k in keep):
            keep.append(d)
    return keep


def append(path, header, rows):
    new = not os.path.exists(path)
    with open(path, "a", newline="") as f:
        w = csv.writer(f)
        if new:
            w.writerow(header)
        w.writerows(rows)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--start", required=True); ap.add_argument("--end", required=True)
    ap.add_argument("--slots", required=True, help="comma-separated HH:MM (SGT)")
    ap.add_argument("--model", default="yolo11s.pt"); ap.add_argument("--conf", type=float, default=0.15)
    ap.add_argument("--out", required=True); ap.add_argument("--crops", default=None)
    ap.add_argument("--workers", type=int, default=8)
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    if a.crops:
        os.makedirs(a.crops, exist_ok=True)
    model = YOLO(a.model)
    done_path = os.path.join(a.out, "_done.txt")
    done = set(open(done_path).read().split()) if os.path.exists(done_path) else set()

    d0, d1 = date.fromisoformat(a.start), date.fromisoformat(a.end)
    stamps = [f"{d0 + timedelta(days=k)}T{s}:00" for k in range((d1 - d0).days + 1) for s in a.slots.split(",")]
    todo = [s for s in stamps if s not in done]
    print(f"{len(todo)} timestamps to do ({len(stamps) - len(todo)} already done)")

    pool = ThreadPoolExecutor(a.workers)
    for n, ts in enumerate(todo, 1):
        t0 = time.time()
        try:
            item = get(API.format(ts))["items"][0]
        except Exception as e:
            print(f"{ts}: metadata failed ({e}); skipping", file=sys.stderr); continue
        cams = [c for c in item.get("cameras", []) if c["image_metadata"]["width"] == 1920]
        imgs = list(pool.map(lambda c: (c, get(c["image"], raw=True)), cams))
        frames, motos, day = [], [], ts[:10]
        for cam, blob in imgs:
            try:
                im = Image.open(io.BytesIO(blob)).convert("RGB")
            except Exception:
                continue
            dets = detect(model, im, a.conf)
            cnt = {v: 0 for v in VEH.values()}
            for c, p, b in dets:
                if p >= 0.25:
                    cnt[VEH[c]] += 1
                if c in SMALL:
                    motos.append([ts, cam["timestamp"], cam["camera_id"], VEH[c], round(p, 3)] + [round(v) for v in b])
                    if a.crops and c == 3 and p >= 0.25:
                        x1, y1, x2, y2 = b; pad = 0.3 * (y2 - y1)
                        im.crop((x1 - pad, y1 - 2 * pad, x2 + pad, y2 + pad)).save(
                            os.path.join(a.crops, f"{cam['camera_id']}_{ts.replace(':', '')}_{int(x1)}_{int(y1)}.jpg"))
            frames.append([ts, cam["timestamp"], cam["camera_id"]] + [cnt[v] for v in VEH.values()])
        append(os.path.join(a.out, f"frames_{day}.csv"),
               ["requested_ts", "frame_ts", "camera_id"] + [f"n_{v}" for v in VEH.values()], frames)
        append(os.path.join(a.out, f"moto_{day}.csv"),
               ["requested_ts", "frame_ts", "camera_id", "cls", "conf", "x1", "y1", "x2", "y2"], motos)
        with open(done_path, "a") as f:
            f.write(ts + "\n")
        print(f"[{n}/{len(todo)}] {ts}: {len(frames)} frames, "
              f"{sum(r[3 + 2] for r in frames)} motorcycles (conf>=.25), {time.time() - t0:.0f}s", flush=True)


if __name__ == "__main__":
    main()
