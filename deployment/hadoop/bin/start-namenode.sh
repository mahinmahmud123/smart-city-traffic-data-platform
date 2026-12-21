#!/usr/bin/env bash
# Format the NameNode only when no cluster metadata exists, then run it.
set -euo pipefail

name_dir=/hadoop/dfs/name
mkdir -p "$name_dir"
if [[ ! -f "$name_dir/current/VERSION" ]]; then
  echo "Formatting a new HDFS NameNode at $name_dir"
  hdfs namenode -format -force -nonInteractive
else
  echo "Existing HDFS NameNode metadata found; refusing to reformat"
fi
exec hdfs namenode
