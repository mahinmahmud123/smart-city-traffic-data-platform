# Environment Report

All figures below were measured on the project host during implementation. The
machine-readable snapshot is `docs/environment.json`; raw command output is
`evidence/_environment/environment.txt`.

## 1. Host

| Item | Value |
|---|---|
| OS | Windows 11 (build 26200) |
| CPU | Intel Core i5-8350U |
| Logical processors | 8 |
| Physical memory | 7.92 GiB |
| Free disk at project start | ~30.8 GiB |
| Python | 3.12.6 (project venv) |
| Git | 2.45.1 |

## 2. Docker

| Item | Value |
|---|---|
| Docker Desktop | 4.100.1 |
| Engine | 29.9.3 |
| Compose | v5.7.1 |
| Storage driver | overlayfs (Linux containers) |
| VM CPUs | 8 |
| VM memory | 4,063,928,320 bytes ≈ 3.78 GiB |
| WSL2 `docker-desktop` distro | present |
| Pre-existing unrelated images | 2 images, ~2.09 GB (left untouched) |

**Critical constraint.** The Docker VM has less than 4 GiB RAM. This is smaller
than the host and far smaller than the reference deployment. The project therefore
uses Compose profiles, small JVM heaps, one Spark worker, 8 shuffle partitions,
and a host-side dashboard. During the storage verification the host had only
**0.61 GiB free**; the HDFS containers used ~686 MiB inside the VM.

## 3. Software versions

| Component | Version | Image / package |
|---|---|---|
| Hadoop HDFS | 3.5.0 | `sctp/hadoop:3.5.0` (official Apache binary) |
| Spark | 4.3.0 | `sctp/spark:4.3.0` (official Apache binary) |
| Kafka | 4.4.0 | `sctp/kafka:4.4.0` (official Apache binary, KRaft) |
| Flink | 1.20.5 | `sctp/flink:1.20.5` (official Apache binary) |
| Kafka connector | 3.4.0-1.20 | Maven Central mirror |
| Shared JRE base | OpenJDK 17.0.21.1 | `sctp/base-jre17:1.0` |
| Python (host) | 3.12 | venv |
| Python (containers) | 3.10.12 | Ubuntu 22.04 |
| pandas / pyarrow | 2.2.3 / 18.1.0 | pinned |
| Streamlit / Plotly | 1.41.1 / 5.24.1 | pinned |
| pytest | 8.3.4 | pinned |

Version pins match the course reference stack so behaviour remains comparable.

**Why the images are built locally.** `registry-1.docker.io` times out from this
network. The reachable registry mirrors (`docker.1ms.run`,
`docker.m.daocloud.io`) throttle large blobs to roughly 40–140 KiB/s and reject
the `HEAD` probes used by the Docker daemon, so pulling the ~1.7 GB of engine
images is not viable. Instead `deployment/*/Dockerfile` install the same
upstream Apache releases on the locally available `ubuntu:22.04` image. The
topology, versions, and configuration surface are unchanged.

## 4. Memory budget

| Service | Container limit | Heap / process target |
|---|---|---|
| NameNode | 512m | 320m heap |
| DataNode × 3 | 300m each | 192m heap each |
| Spark master | 1200m | 320m master daemon + 512m driver |
| Spark worker | 1350m | 256m worker daemon + 1000m executor |
| Kafka | 640m | 256–384m heap |
| Flink JobManager | 750m | 600m process: 280m heap, 64m off-heap, 160m metaspace, 96m JVM overhead min/max |
| Flink TaskManager | 1000m | 900m process: 64m framework heap, 64m framework off-heap, 64m managed, 64m network min/max |
| Dashboard | host | ~300m |

**Rule:** never run `batch` and `streaming` profiles simultaneously. Storage is
the base layer and owns the persistent HDFS volumes. Flink is configured with
`execution.checkpointing.timeout: 300s`,
`execution.checkpointing.min-pause: 5s`, and
`execution.checkpointing.tolerable-failed-checkpoints: 3` so a slow checkpoint
barrier during the CPU-heavy historical replay does not restart the job.
`compose.yaml` also sets `PYTHONPATH: /opt/project` on both Flink services so
Python UDF workers can import `src.streaming.event_rules`.

### Measured storage footprint (2026-12-15)

| Service | Limit | Measured resident memory |
|---|---|---|
| NameNode | 512m | ~211 MiB |
| DataNode × 3 | 300m each | ~154–161 MiB each |
| One-off Spark smoke driver | 1400m container | ~700 MiB peak (512m driver) |

The four containers were stopped after verification to free host memory. The
volumes remain; restart with the command in `docs/PROGRESS.md` §4.

### Measured streaming footprint (2026-12-16)

During the verified AC04 replay and recovery test the storage containers stayed
running alongside Kafka and Flink. Raw samples are in
`evidence/AC04/resource_samples.csv`; final snapshots are in
`evidence/AC04/final_environment_before_stop.txt` and
`evidence/AC04/post_stop_environment.txt`.

| Service | Limit | Peak sampled resident memory |
|---|---|---|
| Kafka | 640m | ~469 MiB (73.3%) during replay; ~419 MiB before stop |
| Flink JobManager | 750m | ~347 MiB (46.2%) |
| Flink TaskManager | 1000m | ~638 MiB (63.8%) |
| NameNode | 512m | ~325 MiB (63.5%) |
| DataNode × 3 | 300m each | ~215–221 MiB each (72–74%) |

Host free RAM dipped to **0.14 GiB** after the 12k replay drain and was
**0.61 GiB** after Kafka/Flink were stopped following verification. Free disk
was **19.50 GiB** at the end of the phase (19.52 GiB after replay drain), still
above the 8 GiB guard. Only Kafka and Flink were stopped after verification;
the NameNode, three DataNodes, all seven named volumes, and the HDFS staging
artifact remained intact.

## 5. Disk safety

Every download checks for **8 GiB free** before writing and aborts otherwise.
The four HDFS volumes created during storage verification
(`sctp-student_hdfs_{namenode,datanode1,datanode2,datanode3}`) are preserved, as
are existing Kafka and Flink volumes; no `docker system prune`, `volume prune`,
or destructive reset is used.

Approximate footprint:

| Item | Size |
|---|---|
| UCI archive + CSV | ~3 MB |
| Open-Meteo JSON + CSV | ~6 MB |
| TLC January 2024 Parquet | ~48 MB |
| KITTI labels (7,481 files) | ~6 MB |
| `sctp/base-jre17:1.0` | 470 MB |
| `sctp/hadoop:3.5.0` | 2.41 GB |
| `sctp/spark:4.3.0` | 1.66 GB |
| `sctp/kafka:4.4.0` | 747 MB |
| `sctp/flink:1.20.5` | 2.58 GB |
| `sctp/dashboard:1.0` | 1.28 GB |
| All local images together | ≈ 9.1 GB |
| HDFS Silver/Gold + benchmark copies | ~1–2 GB |
| Python venv | ~400 MB |

Free space measured after the storage verification: **8.84 GiB** (unchanged
from before the start because the datasets were not uploaded). After the later
batch, benchmark, and streaming phases, free space measured **19.50 GiB** on
2026-12-16 after stopping Kafka/Flink. This remains above the 8 GiB guard, and
no Docker volumes or HDFS data were pruned to obtain it.

## 6. What was intentionally not installed

- No second Python version; 3.12 is used on the host, 3.10 in containers.
- No host Hadoop/Spark/Kafka/Flink binaries; containers provide the runtimes.
- No Docker Hub images beyond the local `ubuntu:22.04` base; engines are built
  from official Apache distributions (see §3).
- No Streamlit container was required for the demo; the host venv saves RAM.
- No KITTI image archive (registration + ~12 GB).

## 7. Reproduction check

```powershell
.\scripts\00_env_check.ps1
```

This rewrites `docs/environment.json` and `evidence/_environment/` so a reviewer
can compare the documented environment with their own machine.
