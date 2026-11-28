#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 makrohard
# W3 dry run: meshtasticd (Lora Module transparent, meshtastic/firmware PR #12299; podman) <-> this bridge <-> a
# fake LoRaHAM daemon (tools/w3/fake_daemon.py). Loopback only: no radio, no RF.
# Usage: tools/w3/run-w3.sh OUTDIR
#   OUTDIR/dry-<UTC>-v<version>-<loraham_mt tree>-<W3_LABEL>/ gets the proof (version from pyproject.toml; the
#   first 8 hex of `git rev-parse HEAD:loraham_mt`, which a squash or a rebase keeps): MANIFEST.md, config.yaml,
#   bridge.log, meshtasticd.log, fake-daemon.jsonl, client-*.jsonl, run.out, checks.json, SHA256SUMS (sha256 of every other file).
# Env: W3_IMAGE        meshtasticd image with the transparent module (required)
#      W3_IMAGE_TAR    an OCI tar to load when W3_IMAGE is absent; W3_IMAGE_TAR_SHA256 its sha256 (checked first)
#      W3_PODMAN       podman command (default: podman)
#      W3_PY           python for the run and the fake daemon, with `cryptography` (default: python3)
#      W3_BRIDGE_PY    python for the bridge, with `protobuf` (default: python3)
#      W3_MT_PY        python with the `meshtastic` package, the API client (default: python3)
#      W3_BR_PORT / W3_API_PORT  loopback ports (default 24403 / 24404); W3_ROLE (default CLIENT_MUTE)
#      W3_REGION       EU_868 (default) or EU_433, the region meshtasticd is set to
#      W3_LABEL        proof folder label (default: the image tag); W3_SCRATCH  scratch dir (default: a new one,
#                      removed at the end)
set -u
OUT=${1:?usage: run-w3.sh OUTDIR}
H=$(cd "$(dirname "$0")" && pwd); B=$(cd "$H/../.." && pwd)
OUT=$("$H/abspath.sh" -d "$OUT")  # the parts run from tools/w3: every path is made absolute here
export W3_IMAGE=${W3_IMAGE:?set W3_IMAGE to a meshtasticd image with the transparent module}
export W3_PODMAN=${W3_PODMAN:-podman} W3_CTR=${W3_CTR:-w3-meshtasticd}
export W3_BR_PORT=${W3_BR_PORT:-24403} W3_API_PORT=${W3_API_PORT:-24404}
export W3_BRIDGE_SRC=$B W3_BRIDGE_PY=$("$H/abspath.sh" "${W3_BRIDGE_PY:-python3}")
export W3_MT_PY=$("$H/abspath.sh" "${W3_MT_PY:-python3}")
PY=$("$H/abspath.sh" "${W3_PY:-python3}")
[ -n "${W3_IMAGE_TAR:-}" ] && W3_IMAGE_TAR=$("$H/abspath.sh" -d "$W3_IMAGE_TAR")
VER=$(sed -n 's/^version = "\(.*\)"$/\1/p' "$B/pyproject.toml"); TREE=$(git -C "$B" rev-parse HEAD:loraham_mt)
STAMP=$(date -u +%Y%m%dT%H%M%SZ); PROOF=$OUT/dry-$STAMP-v$VER-${TREE:0:8}-${W3_LABEL:-${W3_IMAGE##*:}}; mkdir -p "$PROOF"
OWN_SCRATCH=; S=${W3_SCRATCH:+$("$H/abspath.sh" -d "$W3_SCRATCH")}
[ -n "$S" ] || { S=$(mktemp -d "$OUT/.w3-scratch-XXXXXX"); OWN_SCRATCH=1; }
export TMPDIR=$S/tmp; mkdir -p "$TMPDIR"
P=$W3_PODMAN
run() {
echo "== W3 dry $STAMP proof $(basename "$PROOF")"
if ! $P image exists "$W3_IMAGE"; then
  [ -n "${W3_IMAGE_TAR:-}" ] || { echo "image $W3_IMAGE absent and no W3_IMAGE_TAR"; exit 4; }
  if [ -n "${W3_IMAGE_TAR_SHA256:-}" ]; then
    got=$(sha256sum "$W3_IMAGE_TAR" | cut -d' ' -f1)
    [ "$got" = "$W3_IMAGE_TAR_SHA256" ] || { echo "image tar sha256 $got != $W3_IMAGE_TAR_SHA256"; exit 4; }
  fi
  name=$($P load -q -i "$W3_IMAGE_TAR" | sed -n 's/^Loaded image: //p' | head -1); echo "loaded $name"
  $P tag "$name" "$W3_IMAGE" || exit 4
fi
$P rm -f "$W3_CTR" >/dev/null 2>&1
cat > "$PROOF/config.yaml" <<EOF
Logging:
  LogLevel: debug
General:
  MaxNodes: 200
  MACAddress: 02:57:33:00:00:01
Lora:
  Module: transparent
  TransparentDevice: "127.0.0.1:$W3_BR_PORT"
EOF
{
  echo "# W3 dry run $STAMP"
  echo "- host: $(uname -sr); podman $($P version -f '{{.Client.Version}}' 2>/dev/null)"
  echo "- bridge: v$VER, loraham_mt tree $TREE (git rev-parse HEAD:loraham_mt)" \
       "dirty-files=$(git -C "$B" status --porcelain | grep -v '^??' | wc -l)" \
       "protobufs $([ -e "$B/protobufs/.git" ] && git -C "$B/protobufs" rev-parse HEAD || echo 'not initialised');" \
       "python $($W3_BRIDGE_PY -V 2>&1)"
  echo "- meshtasticd image: $W3_IMAGE id $($P image inspect -f '{{.Id}}' "$W3_IMAGE" | cut -c1-12)" \
       "${W3_IMAGE_TAR:+(from $(basename "$W3_IMAGE_TAR") sha256 ${W3_IMAGE_TAR_SHA256:-unchecked})}"
  echo "- meshtasticd --version: $($P run --rm "$W3_IMAGE" /usr/bin/meshtasticd --version 2>/dev/null | tail -1)"
  echo "- meshtastic python: $($W3_MT_PY -c 'import importlib.metadata as m; print(m.version("meshtastic"))')"
  echo "- tools (sha256/16): w3run.py $(sha256sum "$H/w3run.py" | cut -c1-16), fake_daemon.py" \
       "$(sha256sum "$H/fake_daemon.py" | cut -c1-16), mtclient.py $(sha256sum "$H/mtclient.py" | cut -c1-16)," \
       "run-w3.sh $(sha256sum "$H/run-w3.sh" | cut -c1-16); python $($PY -V 2>&1)"
  echo "- region: ${W3_REGION:-EU_868}"
  echo "- ports: bridge 127.0.0.1:$W3_BR_PORT (the container reaches it via pasta -T), meshtasticd API 127.0.0.1:$W3_API_PORT"
  echo "- bridge cmd: python -m loraham_mt --listen 127.0.0.1:$W3_BR_PORT --conf-socket <scratch>/fd/conf.sock" \
       "--data-socket <scratch>/fd/data.sock --max-power 10"
  echo "- start $(date -u +%FT%TZ)"
} > "$PROOF/MANIFEST.md"
cat "$PROOF/MANIFEST.md"
(cd "$H" && "$PY" -I w3run.py "$PROOF" "$S"); rc=$?
echo "- end $(date -u +%FT%TZ) rc=$rc" >> "$PROOF/MANIFEST.md"
$P rm -f "$W3_CTR" >/dev/null 2>&1
echo "== run end rc=$rc"
}
run 2>&1 | tee "$PROOF/run.out"
(cd "$PROOF" && sync && sha256sum $(ls | grep -v '^SHA256SUMS$') > SHA256SUMS.tmp && mv SHA256SUMS.tmp SHA256SUMS)
# the container's prefs dir belongs to its user namespace: remove the scratch from inside it
[ -n "$OWN_SCRATCH" ] && { $P unshare rm -rf "$S" 2>/dev/null || rm -rf "$S"; }
echo "== done; $PROOF/SHA256SUMS: $(wc -l < "$PROOF/SHA256SUMS") files"
