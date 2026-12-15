#!/usr/bin/env bash
# Try the viewer on the fictional mock data (no real export, no Claude calls).
# Usage: examples/try_mock.sh [extra streamlit args, e.g. --server.port 8502]
# Expects the viewer venv from the README (viewer/.venv); set STREAMLIT to override.
set -euo pipefail
cd "$(dirname "$0")/.."

MOCK=examples/mock-export/data-00000000-0000-4000-8000-000000000000-batch-0000
OUT=examples/outputs
PY="${PYTHON:-python3}"
STREAMLIT="${STREAMLIT:-viewer/.venv/bin/streamlit}"

# Mock Claude Code sessions instead of your own ~/.claude
export CLAUDE_CONFIG_DIR="$PWD/examples/mock-claude"
export VIEWER_CONFIG="$PWD/examples/config.mock.toml"

"$PY" scripts/ClaudeChat/ClaudeChat_stats.py --data "$MOCK" --out "$OUT/ClaudeChat_stats.json" --tz UTC
"$PY" scripts/ClaudeCode/ClaudeCode_stats.py --out "$OUT/ClaudeCode_stats.json" --tz UTC
"$PY" scripts/themes.py --config scripts/themes.example.toml --data "$MOCK" \
    --initiatives examples/initiative_ideas.json --code-stats "$OUT/ClaudeCode_stats.json" \
    --out "$OUT/themes.md"

exec "$STREAMLIT" run viewer/app.py "$@"
