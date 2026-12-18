#!/bin/bash

# Cognexa Start Script
# Activates virtual environment and starts both backend and frontend

set -e

echo "============================================"
echo "    Starting Cognexa"
echo "============================================"
echo ""

# Check if .venv exists
if [ ! -d ".venv" ]; then
    echo "Error: Virtual environment not found"
    echo "Run ./install.sh first"
    exit 1
fi

# Check if .env exists
if [ ! -f ".env" ]; then
    echo "Warning: .env file not found"
    echo "API providers will not work without API keys"
    echo ""
fi

# Activate virtual environment
source .venv/bin/activate

# Start both services using make
echo "Starting backend and frontend..."
echo ""
echo "Frontend: http://localhost:5173"
echo "Backend:  http://localhost:8000"
echo ""
echo "Press Ctrl+C to stop both services"
echo ""

make dev
