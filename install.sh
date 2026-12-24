#!/usr/bin/env bash
set -euo pipefail

REPO="ulekpro100-glitch/ChessBot"
TAG="v1.0.0"
OS="$(uname -s)"
ARCH="$(uname -m)"

case "$OS" in
    Linux)
        if [ "$ARCH" != "x86_64" ] && [ "$ARCH" != "amd64" ]; then
            echo "Unsupported Linux architecture: $ARCH (only x86_64 is available)."
            exit 1
        fi
        ASSET="ChessBot-v1.0.0-linux-x64.zip"
        ROOT="ChessBot-v1.0.0-linux-x64"
        ;;
    Darwin)
        ASSET="ChessBot-v1.0.0-macos-universal.zip"
        ROOT="ChessBot-v1.0.0-macos-universal"
        ;;
    *)
        echo "Unsupported OS: $OS"
        exit 1
        ;;
esac

PY=python3
if ! command -v "$PY" >/dev/null 2>&1; then
    echo "Python 3.10+ is required. Install python3 and run this command again."
    exit 1
fi

INSTALL_DIR="${CHESSBOT_INSTALL_DIR:-$HOME/.local/share/ChessBot}"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

echo "Downloading ChessBot $TAG..."
URL="https://github.com/$REPO/releases/download/$TAG/$ASSET"
if command -v curl >/dev/null 2>&1; then
    curl -fL --retry 3 -o "$TMP/game.zip" "$URL"
elif command -v wget >/dev/null 2>&1; then
    wget -O "$TMP/game.zip" "$URL"
else
    echo "curl or wget is required."
    exit 1
fi

if command -v unzip >/dev/null 2>&1; then
    unzip -q "$TMP/game.zip" -d "$TMP/extract"
else
    "$PY" -m zipfile -e "$TMP/game.zip" "$TMP/extract"
fi

mkdir -p "$INSTALL_DIR"
# Keep saved games and user configuration on update.
shopt -s dotglob nullglob
for item in "$TMP/extract/$ROOT/"*; do
    name="$(basename "$item")"
    case "$name" in
        settings.json|opponents.json|games)
            if [ -e "$INSTALL_DIR/$name" ]; then continue; fi ;;
    esac
    cp -R "$item" "$INSTALL_DIR/"
done
shopt -u dotglob nullglob
chmod +x "$INSTALL_DIR/start_game.sh" "$INSTALL_DIR/stockfish" 2>/dev/null || true

echo "Installing dependencies..."
if [ ! -x "$INSTALL_DIR/.venv/bin/python" ]; then
    "$PY" -m venv "$INSTALL_DIR/.venv"
fi
"$INSTALL_DIR/.venv/bin/python" -m pip install --disable-pip-version-check -q -r "$INSTALL_DIR/requirements.txt"

BIN_DIR="/usr/local/bin"
if [ ! -w "$BIN_DIR" ]; then
    BIN_DIR="$HOME/.local/bin"
fi
mkdir -p "$BIN_DIR"
cat > "$BIN_DIR/chessbot" <<EOF
#!/usr/bin/env bash
exec "$INSTALL_DIR/start_game.sh" "\$@"
EOF
chmod +x "$BIN_DIR/chessbot"

echo "Installed to $INSTALL_DIR"
case ":$PATH:" in
    *":$BIN_DIR:"*) ;;
    *) echo "Add to PATH: export PATH=\"$BIN_DIR:\$PATH\"" ;;
esac
echo "Run: chessbot"

if [ "${CHESSBOT_NO_LAUNCH:-0}" != "1" ]; then
    exec "$BIN_DIR/chessbot"
fi
