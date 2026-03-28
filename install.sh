#!/bin/bash
set -e

echo "Installing semfind..."

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
INSTALL_DIR="/usr/local/bin"

# Build Go client
echo "  Building CLI..."
cd "$SCRIPT_DIR/cmd/semfind"
go build -o "$SCRIPT_DIR/semfind-go" .

# Install Go binary
# Install to anaconda bin (if exists) or /usr/local/bin
ANACONDA_BIN="$(dirname "$(which python3 2>/dev/null)")"
if [ -d "$ANACONDA_BIN" ] && [ -w "$ANACONDA_BIN" ]; then
    cp "$SCRIPT_DIR/semfind-go" "$ANACONDA_BIN/semfind"
    echo "  Installed to $ANACONDA_BIN/semfind"
elif [ -w "$INSTALL_DIR" ]; then
    cp "$SCRIPT_DIR/semfind-go" "$INSTALL_DIR/semfind"
    echo "  Installed to $INSTALL_DIR/semfind"
else
    sudo cp "$SCRIPT_DIR/semfind-go" "$INSTALL_DIR/semfind"
    echo "  Installed to $INSTALL_DIR/semfind"
fi

# Install Python daemon package
echo "  Installing Python daemon..."
pip install -e "$SCRIPT_DIR" --quiet

# Stop any old daemon
if [ -S "$HOME/.semfind/daemon.sock" ]; then
    semfind daemon stop 2>/dev/null || true
fi

# Set up API key config
mkdir -p "$HOME/.semfind"
if [ ! -f "$HOME/.semfind/.env" ]; then
    if [ -n "$GEMINI_API_KEY" ]; then
        echo "GEMINI_API_KEY=$GEMINI_API_KEY" > "$HOME/.semfind/.env"
        echo "  Saved API key to ~/.semfind/.env"
    else
        echo ""
        echo "  ⚠ Set your Gemini API key:"
        echo "    echo 'GEMINI_API_KEY=your-key' > ~/.semfind/.env"
    fi
fi

echo ""
echo "  ✓ semfind installed"
echo ""
echo "  Usage:"
echo "    semfind \"query\" [directory]"
echo "    semfind index [directory]"
echo "    semfind stats [directory]"
echo ""
echo "  The daemon starts automatically on first search."
