#!/usr/bin/env bash
# Arguments arrive as JSON on stdin. Plain-text stdout is a valid result.
set -euo pipefail
python3 -c 'import json,sys; sys.stdout.write(json.load(sys.stdin)["text"])' | sha256sum | cut -d" " -f1
