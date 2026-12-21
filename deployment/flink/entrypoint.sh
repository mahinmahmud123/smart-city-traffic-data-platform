#!/usr/bin/env bash
# Minimal equivalent of the official Flink image entrypoint: merge
# FLINK_PROPERTIES into flink-conf.yaml and dispatch the compose command.
set -euo pipefail

CONF="${FLINK_HOME:-/opt/flink}/conf/flink-conf.yaml"

if [[ -n "${FLINK_PROPERTIES:-}" ]]; then
  printf '\n# Appended from FLINK_PROPERTIES\n%s\n' "${FLINK_PROPERTIES}" >> "$CONF"
fi

case "${1:-}" in
  jobmanager)
    exec "${FLINK_HOME:-/opt/flink}/bin/jobmanager.sh" start-foreground
    ;;
  taskmanager)
    exec "${FLINK_HOME:-/opt/flink}/bin/taskmanager.sh" start-foreground
    ;;
  help|--help|-h)
    exec "${FLINK_HOME:-/opt/flink}/bin/flink" --help
    ;;
  *)
    exec "$@"
    ;;
esac
