#!/bin/bash
# Argus Deployment Script (Ubuntu 24.04)
# Configure ARGUS_HOME (defaults to /root/argus-bot) before running.
set -e

ARGUS_HOME="${ARGUS_HOME:-/root/argus-bot}"
MIROFISH_HOME="${MIROFISH_HOME:-/root/mirofish}"

echo "=== Argus Deployment ==="
cd "$ARGUS_HOME"

# Pull latest code
echo "[1/6] Pulling latest code..."
git pull origin main

# Setup Python venv
echo "[2/6] Setting up Python environment..."
python3.12 -m venv venv --upgrade-deps 2>/dev/null || python3 -m venv venv
source venv/bin/activate

# Install dependencies
echo "[3/6] Installing dependencies..."
pip install -r requirements.txt

# Bootstrap (creates DB, trains initial ML models)
echo "[4/6] Running bootstrap..."
python bootstrap.py

# Setup MiroFish if not already cloned
echo "[5/6] Checking MiroFish..."
if [ ! -d "$MIROFISH_HOME" ]; then
    echo "  Cloning MiroFish..."
    parent_dir="$(dirname "$MIROFISH_HOME")"
    cd "$parent_dir"
    git clone https://github.com/666ghj/MiroFish.git "$(basename "$MIROFISH_HOME")"
    cd "$MIROFISH_HOME"

    # Create MiroFish .env — fill in your own keys before starting MiroFish.
    cat > .env << 'MFENV'
LLM_API_KEY=ollama
LLM_BASE_URL=http://localhost:11434/v1
LLM_MODEL_NAME=llama3.2:3b
ZEP_API_KEY=your_zep_api_key
MFENV

    # Install MiroFish backend dependencies
    if command -v uv &> /dev/null; then
        echo "  Installing MiroFish backend with uv..."
        cd backend
        uv venv
        uv pip install -r requirements.txt 2>/dev/null || pip install -r requirements.txt
        cd ..
    else
        echo "  uv not found — installing MiroFish backend with pip..."
        python3.12 -m venv backend/.venv 2>/dev/null || python3 -m venv backend/.venv
        source backend/.venv/bin/activate
        pip install -r backend/requirements.txt 2>/dev/null || echo "  MiroFish backend deps may need manual install"
        deactivate
    fi

    cd "$ARGUS_HOME"
    echo "  MiroFish cloned to $MIROFISH_HOME"
else
    echo "  MiroFish already exists at $MIROFISH_HOME"
    cd "$MIROFISH_HOME"
    git pull origin main 2>/dev/null || true
    cd "$ARGUS_HOME"
fi

# Restart services
echo "[6/6] Restarting services..."
sudo systemctl restart argus 2>/dev/null || echo "  argus service not installed yet"

# Start MiroFish backend if available
if [ -d "$MIROFISH_HOME/backend" ]; then
    echo "  Starting MiroFish backend on port 5001..."
    cd "$MIROFISH_HOME"
    pkill -f "mirofish.*5001" 2>/dev/null || true
    if [ -f "backend/.venv/bin/python" ]; then
        nohup backend/.venv/bin/python -m uvicorn backend.app:app --host 0.0.0.0 --port 5001 > "$MIROFISH_HOME/mirofish.log" 2>&1 &
    fi
    cd "$ARGUS_HOME"
fi

echo ""
echo "=== Deployment Complete ==="
echo "  Argus: running on port 8000 (API)"
echo "  MiroFish: running on port 5001 (if available)"
echo "  Logs: $ARGUS_HOME/logs/"
