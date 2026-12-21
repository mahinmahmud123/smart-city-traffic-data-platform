# AC05 — Data rules identify and handle relevant anomalies

## What to open

| File | Shows |
|---|---|
| `../AC03/quality_report.json` | UCI/TLC rule reasons, dispositions, reconciliation |
| `../../outputs/reports/lineage.json` | What was transformed into what |
| `../../tests/unit/test_quality_rules.py` | Boundary tests for every rule |
| `../../docs/DATA_QUALITY_REPORT.md` | Human-readable outcomes and limitations |

## Rule families

- UCI: timestamp, volume range, Kelvin range, rain/snow, cloud cover, duplicate
  road-hour.
- TLC: timestamps, positive duration, published month, distance, fare, location
  ids, composite duplicate key.
- Streaming: JSON shape, required ids, source label, UTC event time, nonnegative
  count; plus duplicate and lateness routing.

## Handling

Invalid rows are **quarantined**, not silently dropped. Duplicates are preserved
in a separate dataset with `invalid_reason=duplicate_*`. The raw count must equal
the sum of dispositions or the job fails.

## Reproduce

```powershell
.\.venv\Scripts\python.exe -m pytest tests/unit/test_quality_rules.py -q
```
