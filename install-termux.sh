#!/data/data/com.termux/files/usr/bin/bash
# 7ZON CLI — Termux (Android) uchun o'rnatish.
# Ishlatish:  bash install-termux.sh            (PyPI yoki GitHub'dan)
#             bash install-termux.sh <wheel-URL> (tayyor .whl fayldan)
set -e
echo "⚡ 7ZON CLI o'rnatilmoqda..."
pkg update -y >/dev/null 2>&1 || true
pkg install -y python >/dev/null
SOURCE="${1:-}"
if [ -z "$SOURCE" ]; then
  if pip index versions 7zon-cli >/dev/null 2>&1; then SOURCE="7zon-cli"; else SOURCE="https://github.com/7zon-uz/7ZON-CLI/archive/refs/heads/main.zip"; fi
fi
pip install --upgrade "$SOURCE"
echo
echo "✅ Tayyor! Endi:"
echo "   7zon config set-key     # Gemini kaliti: https://aistudio.google.com/apikey"
echo "   7zon                    # ishga tushirish"
