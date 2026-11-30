#!/usr/bin/env bash
# MyVoice Studio + free AI engine (ACE-Step 1.5) on your own computer.
# Linux with an NVIDIA GPU (4 GB+ VRAM) or a Mac with Apple Silicon.
# First start downloads the AI model (several GB), later starts are quick.
set -e
HERE="$(cd "$(dirname "$0")" && pwd)"
cd "$HERE"

if ! command -v uv >/dev/null 2>&1; then
  echo "Installing uv (Python package manager)…"
  curl -LsSf https://astral.sh/uv/install.sh | sh
  export PATH="$HOME/.local/bin:$PATH"
fi
command -v git >/dev/null 2>&1 || { echo "Please install git first."; exit 1; }

if [ ! -d ACE-Step-1.5 ]; then
  echo "Downloading the ACE-Step 1.5 AI engine…"
  git clone --depth 1 https://github.com/ace-step/ACE-Step-1.5.git
fi
(cd ACE-Step-1.5 && uv sync)

# Detect GPU memory so the server can pick the best-quality models this computer can run
if command -v nvidia-smi >/dev/null 2>&1; then
  GB=$(nvidia-smi --query-gpu=memory.total --format=csv,noheader,nounits | head -1 | awk '{printf "%d", $1/1024}')
elif [ "$(uname -s)" = "Darwin" ]; then
  GB=$(( $(sysctl -n hw.memsize) / 1073741824 / 2 ))   # Apple silicon shares memory; use about half
else
  GB=0
fi
export MYVOICE_GPU_GB="$GB"
echo "GPU memory: ${GB} GB  (16 GB or more unlocks the XL 'Maximum' quality models)"
export ACESTEP_ON_DEMAND_MODEL_LOAD=true   # loads the 'base' model when stems / add-vocals / full-band are asked for
if [ "$(uname -s)" = "Darwin" ] && [ "$(uname -m)" = "arm64" ]; then
  export ACESTEP_LM_BACKEND=mlx TOKENIZERS_PARALLELISM=false
fi

echo "Starting the AI engine in the background (log: engine/ace-step.log)…"
(cd ACE-Step-1.5 && uv run acestep-api --host 127.0.0.1 --port 8001) > ace-step.log 2>&1 &
ACE_PID=$!
trap 'kill $ACE_PID 2>/dev/null || true' EXIT

uv venv --quiet .venv >/dev/null 2>&1 || true
uv pip install --quiet --python .venv/bin/python -r requirements.txt
.venv/bin/python myvoice_server.py
