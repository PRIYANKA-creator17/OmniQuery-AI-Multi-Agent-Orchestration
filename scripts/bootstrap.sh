#!/bin/bash
set -euo pipefail

echo "============================================"
echo "  OmniQuery-AI Data Bootstrap"
echo "============================================"
echo ""

# Navigate to project root
cd "$(dirname "$0")/.."

echo "[1/5] Generating synthetic ecommerce database..."
python -m data.bootstrap.generate_ecommerce
echo ""

echo "[2/5] Generating synthetic enterprise documents..."
python -m data.bootstrap.generate_docs
echo ""

echo "[3/5] Downloading Spider dataset (optional)..."
python -m data.bootstrap.download_spider || echo "  Skipped (install 'datasets' package for Spider)"
echo ""

echo "[4/5] Downloading BEIR datasets (optional)..."
python -m data.bootstrap.download_beir || echo "  Skipped (install 'datasets' package for BEIR)"
echo ""

echo "[5/5] Building FAISS index and schema registry..."
python -m data.bootstrap.build_indices
echo ""

echo "============================================"
echo "  Bootstrap complete!"
echo "============================================"
echo ""
echo "Next steps:"
echo "  1. Ensure Ollama is running: ollama serve"
echo "  2. Pull the model: ollama pull phi"
echo "  3. Start the API server: python -m api.main"
echo "  4. Or start the Gradio UI: python app.py"
