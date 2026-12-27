#!/usr/bin/env bash
set -euo pipefail
artifact="org/apache/$1"
case "$1" in
  flink/*) digest=1086f3eee73d727e234860fcd03adafc0d76f2fc70a25d39c36427693fff749d ;;
  iceberg/*) digest=cdf7357865d8d91764e0f147a2d76bc3e1e2b8792ddc0d3be329b3d34aaf218c ;;
  *) exit 2 ;;
esac
for mirror in https://maven-central.storage-download.googleapis.com/maven2 https://repo.maven.apache.org/maven2 https://repo1.maven.org/maven2; do
  if curl -fsSL --connect-timeout 10 --max-time 100 "$mirror/$artifact" -o "$2.tmp"; then
    if echo "$digest  $2.tmp" | sha256sum -c -; then
      mv "$2.tmp" "$2"
      sha256sum "$2"
      exit 0
    fi
  fi
done
exit 1
