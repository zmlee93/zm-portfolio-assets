# Rider supply proxy: HDB motorcycle-lot occupancy

Hypothesis: riders park and wait near food clusters. Motorcycle lots there should **fill up when riders are idle** (too many riders) and **empty out during meal peaks** (too few riders), measured against each carpark's own baseline for the same hour and weekday.

## Sources (free, public, no key)
| Feed | Endpoint | Refresh |
|---|---|---|
| HDB carpark availability (lot type `Y` = motorcycle) | `api.data.gov.sg/v1/transport/carpark-availability` | ~1 min upstream |
| NEA rainfall, 5-min, ~90 stations | `api-open.data.gov.sg/v2/real-time/api/rainfall` | 5 min |
| HDB Carpark Information (static, SVY21 coords) | data.gov.sg `d_23f946fa557947f93a8043bbef41dd09` | static |
| URA MP19 planning areas | data.gov.sg `d_4765db0e87b9c86336792efe8a1f7a66` | static |

## Coverage (snapshot 2026-12-12)
209 of 2,025 HDB carparks report motorcycle lots (18,076 lots), spread over **13 of 55 planning areas**:
Bukit Merah 54, Sengkang 45, Queenstown 41, Clementi 18, Geylang 13, Marine Parade 10, Hougang 8, Ang Mo Kio 6, Kallang 5, Outram 4, Bedok 3, Bukit Timah 1, Tanglin 1.
No coverage in the North region, Tampines, Jurong West, Punggol, Woodlands or Yishun. Mall/URA lots (LTA DataMall) are the planned extension.

## Layout
- `scripts/collect.py`: snapshot collector, run by `.github/workflows/rider-supply-collect.yml`
- `scripts/build_reference.py`: one-off join → `reference/hdb_moto_carparks.csv` (lat/lon, planning area)
- `data/hdb_moto/`, `data/rainfall/`: daily CSVs (SGT)

## Direction test (after ~10–14 days)
1. Same-slot baseline per carpark (hour × weekday). Does occupancy deviate at 11:30–13:30 and 18:00–20:30?
2. Is the deviation larger in carparks close to food clusters than in purely residential ones?
3. Does occupancy shift during heavy rain (riders log off → lots fill / bikes go home)?
4. Flag stuck sensors (e.g. `lots_available` constant for 24h).

## Historical camera pipeline (`scripts/camera_history.py`)
LTA's public traffic cameras were switched off on 30 Jun 2026 (8 checkpoint/Sentosa cameras remain), but
`api.data.gov.sg/v1/transport/traffic-images?date_time=` still serves the archive: ~87 cameras from 2017 to
29 Jun 2026, images on `images.data.gov.sg`, frames refresh about every 2 min. 79 cameras are 1920x1080.

- Detector: pretrained YOLO11s (COCO), 2x2 overlapping tiles at 1280px, about 1.2 s per frame on 4 CPUs.
- Stores counts per frame plus every motorcycle/bicycle box (size, position). Images are not stored in the repo.
- Known limits: motorcycles under ~30px (far field) are mostly missed, so build the index on a per-camera
  near-field zone. Exclude checkpoint cameras (27xx Woodlands/BKE, 47xx Tuas/AYE): their traffic is dominated by
  cross-border commuters.
- HDB carpark history is also available (`carpark-availability?date_time=`): ~187 motorcycle-lot carparks in
  Jan 2023, ~207 in May 2026, which overlaps the camera archive for calibration.

## Pilot findings (2026-12-12)
Camera pilot: 18–23 May 2026, 13 slots/day, 79 HD cameras, YOLO11s; 69 of 91 timestamps done (Mon–Fri full).
- Precision looked high in visual spot checks (all sampled crops were motorcycles). Recall is poor below ~30px.
- Expressway motorcycles (checkpoints and Sentosa excluded) follow the **commuter** peak, not meal peaks:
  ~15/slot at 11:30–13:00 (the daily low), ~50/slot at 18:00–18:30, then a cliff after 19:00 that also hits cars
  (cars fall from ~1,050 to ~480 per slot by 19:30). That fits detection failing after dark, which cuts out the dinner peak. 
- Visible delivery boxes are rare in lunch-time near-field crops; most top boxes are small personal cases.
- Only 2 raining slots in the pilot week: not enough to test rain.

HDB motorcycle lots: **not a live occupancy signal.** Across 27 historical timestamps (18, 19 and 24 May 2026,
07:00–23:00) only 10 of 207 carparks changed `lots_available` at all; update timestamps refresh but values stay put.
Car lots at the same carparks do move.
