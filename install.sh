#!/bin/bash

# Cognexa Installation Script
# Checks dependencies, creates virtual environment, and sets up the project

set -e

echo "============================================"
echo "    Cognexa Installation Script"
echo "============================================"
echo ""

# Color codes
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m' # No Color

# Check Python version
echo "Checking Python version..."
if ! command -v python3 &> /dev/null; then
    echo -e "${RED}✗ Python 3 is not installed${NC}"
    echo "Please install Python 3.11 or higher"
    exit 1
fi

PYTHON_VERSION=$(python3 --version | cut -d' ' -f2 | cut -d'.' -f1,2)
REQUIRED_VERSION="3.11"

if (( $(echo "$PYTHON_VERSION < $REQUIRED_VERSION" | bc -l) )); then
    echo -e "${RED}✗ Python $PYTHON_VERSION found, but Python $REQUIRED_VERSION+ is required${NC}"
    exit 1
fi
echo -e "${GREEN}✓ Python $PYTHON_VERSION found${NC}"

# Check Node.js version
echo "Checking Node.js version..."
if ! command -v node &> /dev/null; then
    echo -e "${RED}✗ Node.js is not installed${NC}"
    echo "Please install Node.js 18 or higher"
    exit 1
fi

NODE_VERSION=$(node --version | cut -d'v' -f2 | cut -d'.' -f1)
REQUIRED_NODE="18"

if (( NODE_VERSION < REQUIRED_NODE )); then
    echo -e "${RED}✗ Node.js v$NODE_VERSION found, but v$REQUIRED_NODE+ is required${NC}"
    exit 1
fi
echo -e "${GREEN}✓ Node.js v$NODE_VERSION found${NC}"

# Check npm
if ! command -v npm &> /dev/null; then
    echo -e "${RED}✗ npm is not installed${NC}"
    exit 1
fi
echo -e "${GREEN}✓ npm found${NC}"

echo ""
echo "--------------------------------------------"
echo "Setting up Python virtual environment..."
echo "--------------------------------------------"

# Create virtual environment if it doesn't exist
if [ ! -d ".venv" ]; then
    python3 -m venv .venv
    echo -e "${GREEN}✓ Virtual environment created${NC}"
else
    echo -e "${YELLOW}! Virtual environment already exists${NC}"
fi

# Activate virtual environment
source .venv/bin/activate

# Install Python dependencies
echo "Installing Python dependencies..."
.venv/bin/pip install --upgrade pip > /dev/null
.venv/bin/pip install -r requirements.txt
echo -e "${GREEN}✓ Python dependencies installed${NC}"

echo ""
echo "--------------------------------------------"
echo "Setting up Node.js dependencies..."
echo "--------------------------------------------"

# Install Node dependencies
cd frontend
npm install
cd ..
echo -e "${GREEN}✓ Node.js dependencies installed${NC}"

echo ""
echo "--------------------------------------------"
echo "Environment configuration"
echo "--------------------------------------------"

# Check if .env exists
if [ ! -f ".env" ]; then
    echo "Creating .env file from template..."
    cp .env.example .env
    echo -e "${GREEN}✓ .env file created${NC}"
    echo ""
    echo -e "${YELLOW}IMPORTANT: Edit .env file and add your API keys:${NC}"
    echo "  - SERPAPI_API_KEY (Google Trends)"
    echo "  - TAVILY_API_KEY (Web research)"
    echo "  - YOUTUBE_API_KEY (YouTube data)"
    echo "  - HINDSIGHT_API_KEY (Optional - Memory cloud)"
    echo ""
    echo "Run: nano .env  (or your preferred editor)"
else
    echo -e "${YELLOW}! .env file already exists - skipping${NC}"
fi

echo ""
echo "============================================"
echo -e "${GREEN}Installation complete!${NC}"
echo "============================================"
echo ""
echo "Next steps:"
echo "  1. Edit .env file with your API keys: nano .env"
echo "  2. Start Cognexa: ./start.sh"
echo "     (or manually: make dev)"
echo ""
echo "URLs after starting:"
echo "  - Frontend: http://localhost:5173"
echo "  - Backend:  http://localhost:8000"
echo "  - API Docs: http://localhost:8000/docs"
echo ""
