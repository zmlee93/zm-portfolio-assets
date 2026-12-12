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
