#!/usr/bin/env bash
# The guest halves of EGL, OpenVG and OpenGL ES (src/khr) on Windows: scripts/build-hosted-khr.sh for the MSYS2 UCRT64
# shell. PDK headers and import libraries, arm-none-eabi GCC (pacman: mingw-w64-ucrt-x86_64-arm-none-eabi-gcc),
# elf2e32_next at the revision of sources.lock.
#   $env:MSYSTEM='UCRT64'; C:\\msys64\\usr\\bin\\bash.exe -lc 'bash /c/.../qembian/scripts/win/khr.sh [DEVICE]'
set -euo pipefail
command -v git >/dev/null || PATH="$PATH:/c/Program Files/Git/cmd"
cd "$(dirname "$0")/../.."
root=$PWD; mix=$(cygpath -m "$root"); dev=${1:-nokia-808-rm807}
out=$root/build/khr-win; sdk=$out/pdk/epoc32
mkdir -p "$out"
if [ ! -f "$sdk/release/armv5/urel/usrt4_0.lib" ] || [ ! -f "$sdk/release/armv5/lib/euser.dso" ]; then
  "${WIN_PYTHON:?a Python with py7zr}" "$mix/scripts/win/pdk_libs.py" "$mix/build/khr-win/pdk"
fi
[ -d "$sdk/include" ] || cp -r "$root/build/epocroot/epoc32/include" "$sdk/"
if [ ! -x "$out/elf2e32.exe" ]; then
  rev=6a1d311f54098d2e41e43c2117bfbfe08ba00f11
  [ -d external/elf2e32_next ] || git clone -q -c core.autocrlf=false https://github.com/fedor4ever/elf2e32_next.git external/elf2e32_next
  rm -rf "$out/converter"; mkdir -p "$out/converter"
  git -C external/elf2e32_next -c core.autocrlf=false archive "$rev" | tar -x -C "$out/converter"
  (
    cd "$out/converter"
    for p in "$root"/patches/elf2e32_next/*.patch; do patch -s --binary -p1 < "$p"; done
    mkdir -p obj
    find lib src \( -name '*.c' -o -name '*.cpp' \) -print0 | xargs -0 -P8 -n1 bash -c '
      case "$0" in *.c) cc=(gcc);; *) cc=(g++ -std=c++14 -include cstdint -fpermissive -w);; esac
      "${cc[@]}" -O1 -Iinclude -Isrc -Ilib/elf -Ilib/e32 -Ilib/getopt -c "$0" -o "obj/${0//\//_}.o"'
    g++ -static -o "$out/elf2e32.exe" obj/*.o
  )
fi
dir=$(cygpath -u "$(python3 -I tools/device.py paths --help >/dev/null 2>&1; SYBORG_DEVICE=$dev python3 -I tools/device.py paths dir)")
rm -rf "$dir/khr/obj/inc" "$dir/khr/obj/sfinc"		# ln makes copies here, which a second run cannot replace
S3SDK="$mix/build/khr-win/pdk/epoc32" ELF2E32="$out/elf2e32.exe" KHR_PREFIX=/ucrt64/bin/arm-none-eabi bash src/khr/build.sh --device "$dev"
