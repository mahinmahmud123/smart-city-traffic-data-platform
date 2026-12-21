# Environment evidence

- `environment.json` / `environment.txt` are produced by
  `scripts/00_env_check.ps1`. They record OS build, CPU, physical memory, free
  disk, Python, Docker engine, Compose, VM CPUs/memory, images, and running
  containers.
- `base_image_build.log` is the full output of the first successful build of
  `sctp/base-jre17:1.0` (the build that failed on an HTTPS APT mirror is
  described in `docs/IMPLEMENTATION_LOG.md`).
- `image_build.log` is the full output of `scripts/05_build_images.ps1`.
- `image_pull_attempts_failed.txt` records the abandoned `docker pull` probes
  against Docker Hub and the reachable registry mirrors; the images are now
  built locally from official Apache binaries.
- `compose_config_check.txt` records `docker compose ... config --quiet` for all
  four profiles (exit 0 each).
- `kafka_smoke.log` records the Kafka image starting a KRaft broker and logging
  `Kafka Server started`, proving the entrypoint/format fix.
- `docs/ENVIRONMENT_REPORT.md` interprets the numbers and states the resource
  policy (sequential heavy profiles, 8 GiB disk guard).

This folder is not an AC by itself; it supports AC02 (capacity) and the
reproducibility claims throughout the report.
