#!/bin/bash
# Argus Monitoring Script

echo "============================================================"
echo "  Argus AI Trading Bot - Status Monitor"
echo "============================================================"
echo ""

# Check if process is running
if pgrep -f "python.*main.py" > /dev/null; then
    echo "✓ Argus is RUNNING"
    PID=$(pgrep -f "python.*main.py")
    echo "  PID: $PID"
    echo "  Uptime: $(ps -p $PID -o etime= | xargs)"
else
    echo "✗ Argus is NOT RUNNING"
fi

echo ""
echo "Recent logs (last 20 lines):"
echo "------------------------------------------------------------"
tail -n 20 logs/argus.log 2>/dev/null || echo "No logs found"

echo ""
echo "Database stats:"
echo "------------------------------------------------------------"
sqlite3 data/nifty_bot.db "SELECT 'OHLCV rows: ' || COUNT(*) FROM ohlcv;"
sqlite3 data/nifty_bot.db "SELECT 'Features rows: ' || COUNT(*) FROM features;"
sqlite3 data/nifty_bot.db "SELECT 'Trades: ' || COUNT(*) FROM pattern_memory;"

echo ""
echo "ML Training status:"
echo "------------------------------------------------------------"
if [ -f "data/ml_training/predictions.json" ]; then
    echo "Predictions file: $(wc -l < data/ml_training/predictions.json) lines"
else
    echo "No predictions yet"
fi

if [ -f "data/ml_models/xgboost_model.json" ]; then
    echo "✓ XGBoost model trained"
else
    echo "⚠ XGBoost model not trained yet"
fi

if [ -f "data/ml_models/lstm_model.h5" ]; then
    echo "✓ LSTM model trained"
else
    echo "⚠ LSTM model not trained yet (needs 50+ trades)"
fi

echo ""
echo "============================================================"
