#!/bin/bash
set -e

# Ensure data directories exist
mkdir -p data/logs data/models

# Start the background trading loop (main.py) in the background
echo "Starting Argus background brain..."
python3 main.py &

# Start the Streamlit dashboard in the foreground
echo "Starting Argus Streamlit dashboard on port 8501..."
streamlit run src/dashboard/app.py --server.port=8501 --server.address=0.0.0.0
