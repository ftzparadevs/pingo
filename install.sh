#!/bin/sh
# Instala o Pingo para o usuário atual: ícone, menu de aplicativos e início automático.
# Uso: ./install.sh            instala
#      ./install.sh --remove   desinstala
set -eu
dir=$(cd "$(dirname "$0")" && pwd)
data=${XDG_DATA_HOME:-$HOME/.local/share}
conf=${XDG_CONFIG_HOME:-$HOME/.config}
icon="$data/icons/hicolor/scalable/apps/pingo.svg"
menu="$data/applications/pingo.desktop"
auto="$conf/autostart/pingo.desktop"

if [ "${1:-}" = "--remove" ]; then
    rm -f "$icon" "$menu" "$auto"
    echo "Pingo removido do menu e da inicialização."
    exit 0
fi

mkdir -p "$(dirname "$icon")" "$(dirname "$menu")" "$(dirname "$auto")"
cp "$dir/assets/icon.svg" "$icon"
cat > "$menu" <<EOF
[Desktop Entry]
Type=Application
Name=Pingo
Comment=Widget de voz para o OpenWhispr (F9)
Exec=/usr/bin/python3 "$dir/pingo.py"
Icon=pingo
Terminal=false
Categories=Utility;
Keywords=voz;ditado;gota;
EOF
cp "$menu" "$auto"
gtk-update-icon-cache -f -t "$data/icons/hicolor" >/dev/null 2>&1 || true
echo "Pingo instalado. Abra pelo menu de aplicativos; no próximo login ele abre sozinho."
