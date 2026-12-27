#!/usr/bin/env bash
set -euo pipefail
artifact="org/apache/$1"
for mirror in https://maven-central.storage-download.googleapis.com/maven2 https://repo.maven.apache.org/maven2 https://repo1.maven.org/maven2; do
  if curl -fsSL --connect-timeout 10 --max-time 100 "$mirror/$artifact" -o "$2.tmp"; then
    if jar tf "$2.tmp" >/dev/null; then
      mv "$2.tmp" "$2"
      sha256sum "$2"
      exit 0
    fi
  fi
done
exit 1
