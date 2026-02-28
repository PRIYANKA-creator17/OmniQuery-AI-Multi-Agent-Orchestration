#!/bin/bash
set -euo pipefail

echo "============================================"
echo "  OmniQuery-AI Evaluation Pipeline"
echo "============================================"
echo ""

cd "$(dirname "$0")/.."

python -m eval.runner

echo ""
echo "============================================"
echo "  Evaluation complete!"
echo "  Reports saved to eval/reports/"
echo "============================================"
