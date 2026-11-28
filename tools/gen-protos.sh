#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 makrohard
# Generates loraham_mt/pb/*_pb2.py from the pinned meshtastic/protobufs submodule.
# The .proto files are used as they are; only the generated imports are made package-relative.
# The generated modules are committed; CI checks that they equal this script's output.
# Usage: tools/gen-protos.sh [python]   (the python needs grpcio-tools)
set -eu
cd "$(dirname "$0")/.."
PY=${1:-python3}
OUT=loraham_mt/pb
rm -f "$OUT"/*_pb2.py
"$PY" -m grpc_tools.protoc -Iprotobufs --python_out="$OUT" protobufs/nanopb.proto protobufs/meshtastic/*.proto
mv "$OUT"/meshtastic/*_pb2.py "$OUT"/ && rmdir "$OUT"/meshtastic
sed -i -E 's/^from meshtastic import ([a-z_0-9]+_pb2)/from . import \1/; s/^import nanopb_pb2/from . import nanopb_pb2/' "$OUT"/*_pb2.py
echo "generated $(ls "$OUT"/*_pb2.py | wc -l) modules from protobufs $(git -C protobufs rev-parse HEAD)"
