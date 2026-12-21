# Automated test evidence

| File | Produced by |
|---|---|
| `unit_tests.xml` | `pytest tests/unit --junitxml ...` |
| `integration_tests.xml` | `pytest tests/integration --junitxml ...` |

Integration tests skip with explicit instructions when an artifact has not been
produced yet, so a skip is never a silent pass.

Run:

```powershell
.\scripts\80_run_tests.ps1
```
