#!/usr/bin/env bash
set -eu
cd "$(dirname "$0")"
if [ ! -f mobile.onnx ]; then
  echo "Missing MobileNetV2. See README.md for the one-time download."
  exit 1
fi
echo 'c0c3f76d93fa3fd6580652a45618618a220fced18babf65774ed169de0432ad5  mobile.onnx' | sha256sum --check
for py in .venv/bin/python ../work/gpu/bin/python ../work/env/bin/python; do
  if [ -x "$py" ]; then
    exec "$py" -B app.py
  fi
done
echo 'Run the environment setup in README.md first.'
exit 1
