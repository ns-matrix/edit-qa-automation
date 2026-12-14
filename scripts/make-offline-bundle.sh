#!/usr/bin/env sh
# Run on a connected build machine, then transfer the resulting archive.
set -eu
OUT="${1:-offline-qa-bundle}"
mkdir -p "$OUT/wheels" "$OUT/browser"
python -m pip download -r requirements.txt -d "$OUT/wheels"
python -m playwright install chromium
# Chromium is machine-dependent; copy the complete browser cache.
cp -R "${PLAYWRIGHT_BROWSERS_PATH:-$HOME/.cache/ms-playwright}/." "$OUT/browser/"
cp -R app examples scripts requirements.txt .env.example README.md "$OUT/"
cat > "$OUT/install-offline.sh" <<'EOF'
#!/usr/bin/env sh
set -eu
python -m venv .venv
. .venv/bin/activate
pip install --no-index --find-links ./wheels -r requirements.txt
export PLAYWRIGHT_BROWSERS_PATH="$(pwd)/browser"
echo "Set PLAYWRIGHT_BROWSERS_PATH to this directory before starting the service"
EOF
chmod +x "$OUT/install-offline.sh"
tar czf "$OUT.tar.gz" "$OUT"
echo "Created $OUT.tar.gz (match OS and architecture with target environment)"
