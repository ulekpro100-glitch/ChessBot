#!/usr/bin/env bash
set -euo pipefail

REPO="ulekpro100-glitch/ChessBot"
TAG="v1.0.10"
OS="$(uname -s)"
ARCH="$(uname -m)"

case "$OS" in
    Linux)
        if [ "$ARCH" != "x86_64" ] && [ "$ARCH" != "amd64" ]; then
            echo "Unsupported Linux architecture: $ARCH (only x86_64 is available)."
            exit 1
        fi
        SHA256="591582f9cba6a5555c93eb4fb26f5c88045539879bf78e7908c1e13f4e1c662c"
        ASSET="ChessBot-v1.0.10-linux-x64.zip"
        ROOT="ChessBot-v1.0.10-linux-x64"
        ;;
    Darwin)
        SHA256="ffebf034b331ebc9fff873879bd1829d032fa434f8364f7bbd7f439632bfc181"
        ASSET="ChessBot-v1.0.10-macos-universal.zip"
        ROOT="ChessBot-v1.0.10-macos-universal"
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

"$PY" - "$TMP/game.zip" "$SHA256" <<'PYTHON'
import hashlib, sys
digest = hashlib.sha256()
with open(sys.argv[1], "rb") as archive:
    for block in iter(lambda: archive.read(1024 * 1024), b""):
        digest.update(block)
if digest.hexdigest() != sys.argv[2]:
    sys.exit("ChessBot archive SHA-256 mismatch. Installation stopped.")
PYTHON

if command -v unzip >/dev/null 2>&1; then
    unzip -q "$TMP/game.zip" -d "$TMP/extract"
else
    "$PY" -m zipfile -e "$TMP/game.zip" "$TMP/extract"
fi

if [ ! -f "$TMP/extract/$ROOT/bot.py" ] || [ ! -f "$TMP/extract/$ROOT/stockfish" ]; then
    echo "Missing ChessBot files in archive." >&2
    exit 1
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
