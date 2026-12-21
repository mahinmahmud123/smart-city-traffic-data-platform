# Risk Register

| ID | Risk | Likelihood | Impact | Mitigation | Status |
|---|---|---|---|---|---|
| R01 | Student ID absent; wrong submission directory | Low | High | Resolved: project renamed to `04-projects/231091015/`; verify before push | Resolved (2026-12-15) |
| R02 | Docker VM (≈3.78 GiB) too small for all services | High | High | Sequential profiles, small heaps, one Spark worker, host dashboard | Controlled |
| R03 | Spark batch OOM during TLC distinct count | Medium | High | 8 shuffle partitions, AQE, 900m executor, persisted frames, stop all else | Controlled |
| R04 | Flink image build fails (PyFlink wheel / connector URL) | Medium | High | Pin Flink 1.20.5 and connector 3.4.0-1.20; build before demo; fallback documented | Monitored |
| R05 | Kafka replay slower than expected | Medium | Medium | 10k events only, acks=all, batching, 3 partitions, wait windows | Controlled |
| R06 | Savepoint recovery test flaky or times out | Medium | High | Fixed job id capture, 45s waits, evidence per step, rerun allowed | Monitored |
| R07 | KITTI image access blocked by registration/12 GB | Certain | Medium | Labels-only manifest, `image_available=false`, manual steps documented, instructor approval needed | Accepted |
| R08 | Host disk below 8 GiB during runs | Medium | High | Download guard, bounded benchmark subset, preserve volumes, no registry pulls (images built locally) | Monitored (8.97 GiB free after image build) |
| R09 | Accidentally claiming exactly-once | Low | High | Sink set to at-least-once; product field and docs repeat the boundary | Controlled |
| R10 | Join of TLC and traffic implying false semantics | Low | Medium | Separate tabs/products; explicit captions; no join code | Controlled |
| R11 | UCI CST/DST ambiguity | Medium | Low | Fixed offset documented; original timestamp retained; UTC derivation reproducible | Accepted |
| R12 | Open-Meteo terms change | Low | Low | Terms note in manifest; recheck before redistribution | Accepted |
| R13 | Unrelated Docker images/containers disturbed | Low | High | No prune; only `sctp-student` services touched; stop-only script | Controlled |
| R14 | Secrets committed | Low | High | `.env` ignored, no credentials used, no push | Controlled |
| R15 | Dashboard shows stale/absent data as if real | Low | Medium | Every figure reads a recorded artifact; missing artifacts show an explicit run command | Controlled |
| R16 | Integration tests pass vacuously | Medium | Medium | Tests skip with explicit messages; acceptance matrix only marks `verified` when artifacts exist | Controlled |
| R17 | Benchmark numbers not comparable | Medium | Medium | Same rows/columns/query; one warm-up excluded; 3 measured runs; plans saved | Controlled |
| R18 | Time zone of Kafka event time replaced by replay time | Low | High | Producer preserves original timestamp; tests assert UTC conversion | Controlled |
| R19 | Savepoint path lost on container removal | Low | Medium | Savepoints on named volume; `99_stop_all.ps1` uses `stop`, never `down -v` | Controlled |
| R20 | Demo machine differs from build machine | Medium | Medium | Environment report, pinned images, `00_env_check`, runbook | Open |

## Escalation triggers

- Free disk < 8 GiB → stop, do not delete volumes, ask the student.
- Two consecutive OOM kills → reduce executor memory or skip benchmark, never
  fabricate results.
- Flink build failure persists → capture the exact error, submit batch + docs,
  and document streaming as blocked rather than simulated.
