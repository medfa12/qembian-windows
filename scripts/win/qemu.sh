#!/usr/bin/env bash
# qemu-system-arm.exe with the Syborg board, native, in the MSYS2 UCRT64 environment.
#   $env:MSYSTEM='UCRT64'; C:\msys64\usr\bin\bash.exe -lc 'bash /c/.../qembian/scripts/win/qemu.sh [clean]'
# Packages: PKGS below (pacman -S --needed). GL: ANGLE's libEGL.dll/libGLESv2.dll through libepoxy.
set -euo pipefail
P=mingw-w64-ucrt-x86_64
PKGS="patch bison flex make diffutils $P-gcc $P-python $P-python-setuptools $P-python-pip $P-ninja $P-pkgconf $P-glib2 $P-pixman $P-SDL2 $P-gtk3 $P-libslirp
      $P-dtc $P-ffmpeg $P-libepoxy $P-angleproject"
[ "${MSYSTEM:-}" = UCRT64 ] || { echo "run with MSYSTEM=UCRT64" >&2; exit 1; }
miss=$(pacman -T $PKGS || true)
[ -z "$miss" ] || { echo "missing packages: pacman -S --needed" $miss >&2; exit 1; }
cd "$(dirname "$0")/../.."
exec bash scripts/build-qemu-modern.sh "$@"
