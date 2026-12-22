#!/bin/sh
# Construye la AppImage de Resizer (17-12-2026).
#
# Uso:  sh appimage/construir.sh /ruta/a/appimagetool-x86_64.AppImage [carpeta de salida]
#
# appimagetool: https://github.com/AppImage/appimagetool/releases
# Crea resizer-vX.Y.AppImage en la carpeta de salida (por defecto, la actual).
# La carpeta de trabajo (Resizer.AppDir) se crea en /tmp y no se borra.

set -eu

if [ $# -lt 1 ]; then
    echo "Uso: sh appimage/construir.sh /ruta/a/appimagetool-x86_64.AppImage [carpeta de salida]" >&2
    exit 1
fi

HERRAMIENTA="$(readlink -f "$1")"
SALIDA="$(readlink -f "${2:-.}")"
RAIZ="$(cd "$(dirname "$0")/.." && pwd)"
VERSION="$(sed -n 's/^VERSION = "\(.*\)"$/\1/p' "$RAIZ/src/resizer.py")"
ID="io.github.lordgault.Resizer"
APPDIR="$(mktemp -d)/Resizer.AppDir"

echo "Resizer $VERSION -> $SALIDA/resizer-v$VERSION.AppImage"

# Los mismos archivos y carpetas que el Flatpak (flatpak/$ID.yml), bajo usr/.
install -Dm755 "$RAIZ/appimage/AppRun" "$APPDIR/AppRun"
for archivo in anfitrion.py conocidas.py deteccion.py lanzadores.py resizer.py traduccion.py \
        estilo.css estilo-variables.css; do
    install -Dm644 "$RAIZ/src/$archivo" "$APPDIR/usr/share/resizer/$archivo"
done
for idioma in en fr de it; do
    install -Dm644 "$RAIZ/po/$idioma.po" "$APPDIR/usr/share/resizer/po/$idioma.po"
done
install -Dm644 "$RAIZ/flatpak/$ID.desktop" "$APPDIR/usr/share/applications/$ID.desktop"
install -Dm644 "$RAIZ/flatpak/$ID.svg" "$APPDIR/usr/share/icons/hicolor/scalable/apps/$ID.svg"
install -Dm644 "$RAIZ/flatpak/$ID.metainfo.xml" "$APPDIR/usr/share/metainfo/$ID.metainfo.xml"

# En la raíz de la AppDir: el lanzador y el icono que pide el formato AppImage.
# appimagetool exige que .DirIcon sea PNG: appimage/$ID.png es el mismo icono
# convertido a 256x256 con rsvg-convert (17-12-2026).
cp "$RAIZ/flatpak/$ID.desktop" "$APPDIR/$ID.desktop"
cp "$RAIZ/appimage/$ID.png" "$APPDIR/$ID.png"
ln -s "$ID.png" "$APPDIR/.DirIcon"

# ARCH: dentro solo hay scripts, así que appimagetool no puede adivinarla.
# -n: no valida la ficha AppStream (es la sencilla, sin los requisitos de Flathub).
ARCH=x86_64 VERSION="$VERSION" "$HERRAMIENTA" -n "$APPDIR" "$SALIDA/resizer-v$VERSION.AppImage"
