# Decisions (ADR summary)

## D01 — Use the existing Docker Desktop instead of reinstalling

**Context.** Docker Desktop 4.100.1 was already present and the daemon started
successfully. **Decision.** Reuse it and record engine/Compose versions.
**Consequence.** No destructive reinstall; the 4 GB VM limit is an accepted
constraint.

## D02 — Sequential Compose profiles, not simultaneous services

**Context.** The VM has ~3.78 GiB RAM; storage + batch + streaming would exceed
it. **Decision.** `storage` always on; `batch` and `streaming` are mutually
exclusive; the runbook stops Spark before Kafka/Flink. **Consequence.** Two
phases instead of one; every mandatory engine still runs for real.

## D03 — Three DataNodes with replication 3

**Context.** DistributedsStorage is assessed. **Decision.** Keep the instructor
topology (1 NameNode + 3 DataNodes, replication 3) and pay the ~1.4 GB cost.
**Consequence.** fsck and block-location evidence are genuine.

## D04 — Spark standalone with one worker and 8 shuffle partitions

**Context.** Memory is the binding constraint. **Decision.** One worker (2 cores,
1000m), 900m executor, AQE on, 8 shuffle partitions, client-mode driver in the
master container. **Consequence.** Slower but stable; no OOM-kill loop.

## D05 — Read Bronze from HDFS, not local CSV

**Context.** The reference job read a local CSV. **Decision.** Upload Bronze to
HDFS and pass `hdfs://namenode:9000/...` URIs to Spark. **Consequence.** AC02 is
demonstrated by actual Spark read/write, not only by a running NameNode.

## D06 — Keep UCI and TLC semantically separate

**Context.** Both are "traffic" but different phenomena. **Decision.** No join;
separate products, separate SQL, separate dashboard tabs, explicit captions.
**Consequence.** Fewer "joined" visuals, but no false claims.

## D07 — Fixed UTC−06:00 for UCI timestamps

**Context.** UCI documents local CST but provides no offset column. **Decision.**
Apply a fixed `Etc/GMT+6` interpretation, keep the original timestamp, and
document the assumption. **Consequence.** Hourly UTC buckets are reproducible;
DST transitions are not reconstructed.

## D08 — Open-Meteo as an independent series, no factual join

**Context.** The API returns reanalysis at a grid point, not a station reading.
**Decision.** Acquire and type it as `weather_hourly_clean`, but do not publish a
traffic-weather join as fact. **Consequence.** AC01 has a real API source without
misleading semantics.

## D09 — KITTI labels only, images explicitly unavailable

**Context.** Images require registration and ~12 GB; disk and time are limited.
**Decision.** Acquire official labels/devkit (~6 MB), build a metadata manifest
with `image_available=false`, document manual enrichment. **Consequence.** The
product is honest but needs instructor approval as a label-only corpus.

## D10 — Add dedupe and recovery to the reference Flink job

**Context.** The reference job neither deduplicated nor verified checkpoint
recovery, while AC04/T08 require it. **Decision.** Add keyed `ValueState` dedupe,
side outputs for duplicate/invalid/late, and a savepoint/outage/resume test.
**Consequence.** More code, but the assessed behaviour is actually executed.

## D11 — At-least-once Kafka sink, no exactly-once claim

**Context.** A transactional sink plus idempotent consumers is out of scope for
the remaining time. **Decision.** Use `AT_LEAST_ONCE`, collapse duplicate
emissions by window grain, and state the boundary in product and docs.
**Consequence.** Honest delivery semantics; duplicate evidence is visible.

## D12 — Contract validation without a heavy dependency

**Context.** `jsonschema` is available only as a Streamlit transitive dependency.
**Decision.** Implement the used JSON-Schema subset in `src/products/validate.py`
and test it. **Consequence.** Deterministic validation with no extra install and
an auditable rule set.

## D13 — Dashboard on the host

**Context.** A Streamlit container would add ~300–500 MB to a full VM.
**Decision.** Run Streamlit in the host venv; keep an optional Compose profile
for reproducibility. **Consequence.** More host memory headroom during demos.

## D14 — No commits, pushes, or credentials

**Context.** Gitee fork credentials were not supplied.
**Decision.** Keep everything local under `04-projects/231091015/`, and document
the exact human submission steps. **Consequence.** Nothing is published without
the student's approval.

## D15 — Bounded replays and experiments

**Context.** Full TLC month benchmarks are slow under 4 GB. **Decision.** Use a
three-day TLC subset (~290k rows) for experiments while the 1M+ distinct-count
check runs once in the main batch job. **Consequence.** Benchmarks are
controlled and repeatable; the large-scale requirement is still proven.

## D16 — Build engine images from official Apache binaries

**Context.** `registry-1.docker.io` is unreachable and the reachable mirrors
throttle blobs to 40–140 KiB/s and reject the daemon's `HEAD` probes.
**Decision.** Build `sctp/{base-jre17,hadoop,spark,kafka,flink,dashboard}` from
the official Apache tarballs on the locally cached `ubuntu:22.04` image; keep
the same upstream versions and the same Compose service/topology contract.
**Consequence.** No dependency on an unreachable registry. Builds are
reproducible from `deployment/*/Dockerfile`, but image digests differ from the
instructor's reference images; this deviation is documented here and in
`docs/ENVIRONMENT_REPORT.md`.
