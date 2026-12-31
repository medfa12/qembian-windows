# Nokia 808 PureView and Nokia N8 on native Windows

This fork builds and runs qembian's Nokia 808 (Belle FP2, 113.010.1508) and Nokia N8 (Belle Refresh, 111.040.1511) on
Windows itself: no Linux, WSL, container or virtual machine. The phone is a normal window you click in.

**No firmware is included, and nothing here downloads any.** You need the flash files of your own phone.

## What you need

- Windows 10 or 11, 64-bit, about 20 GB free. Tested on one Windows 11 PC.
- [Git for Windows](https://git-scm.com), [Python](https://www.python.org) 3.11 or newer (3.14 tested) with
  `python -m pip install py7zr`.
- [Strawberry Perl](https://strawberryperl.com) in `C:\Strawberry` (or set `SBS_PERL` to its `perl.exe`).
- [MSYS2](https://www.msys2.org) in `C:\msys64` (or set `MSYS2_ROOT`), with these packages (in an MSYS2 window):

  ```sh
  P=mingw-w64-ucrt-x86_64
  pacman -S --needed patch bison flex make diffutils tar mingw-w64-i686-gcc $P-gcc $P-python $P-python-setuptools \
    $P-python-pip $P-ninja $P-pkgconf $P-glib2 $P-pixman $P-SDL2 $P-gtk3 $P-libslirp $P-dtc $P-ffmpeg \
    $P-libepoxy $P-angleproject $P-arm-none-eabi-gcc
  ```

- The flash files, with these exact names. Other languages and regions have other files, which these profiles do not
  accept; `docs/adding-a-device.md` is about making a profile for them.

  | Phone | File | SHA-256 |
  |---|---|---|
  | 808 RM-807 | `RM-807_113.010.1508_79u_prd.core.fpsx` | `0087c148cbeebd7a0fd1f8a119d8233d8189c8a4e78ff26a571598c24d5f5c4d` |
  | | `RM-807_113.010.1508_04.01_Russian_79u_prd.rofs2.fpsx` | `ac977b0c7cdd15c3ffa011e11e92b0f67e7256242f4cb66f2366c02e1f5f83b7` |
  | | `RM-807_113.010.1508_C00.01_79u_prd.rofs3.fpsx` | `ed1d37366e007f654d639512694cdcc664cb49f885f58f7bd9191acc752f6e1d` |
  | | `RM-807_113.010.1508_U11.01_79u.uda.fpsx` | `065ef46e7401143c6928c7dc59ec5cf9f3818c91165541d3da1efc2d0279fa2c` |
  | N8 RM-596 | `RM-596_111.040.1511_79u_prd.core.fpsx` | `beb56bfd9ce71f58eccd21377789061fd6b78a14404fe02ac2a78c94f0b9700f` |
  | | `RM-596_111.040.1511_02.01_Euro_2_79u_prd.rofs2.fpsx` | `30eea2705c275a08ffbb3ccde795653c5b3b186d6781fd345610dfe7f4db2a86` |
  | | `RM-596_111.040.1511_C14.01_Germany_79u_prd.rofs3.fpsx` | `dcb26cb3a54a5d35bc79f686019c05b224fa7aab226510196ac8c2b230b74ff9` |
  | | `RM-596_111.040.1511_U01.01_79u.uda.fpsx` | `c0fef4866808eb276dd8e47c2445bfcb1bd0a78bb567f9cf994b119255228157` |

## Set it up

Use a short folder without spaces, outside the temp folder (Windows cleans that up, and half a compiler goes missing), and keep the `-c` option: the build cannot use Windows line endings.

```bat
git clone -c core.autocrlf=false https://github.com/medfa12/qembian-windows.git C:\qembian
cd C:\qembian

python scripts\win\setup.py tools
python scripts\win\setup.py phone 808 C:\path\to\your\808-files
python scripts\win\setup.py phone n8 C:\path\to\your\N8-files
```

`tools` downloads the public sources and compilers of `sources.lock` (about 2.2 GB, checked against their hashes) and
builds the kernel and QEMU. `phone` takes a folder or an archive with the files above and builds that phone's ROM; do it
for the phones you have. A step that stopped can be run again: finished ones are skipped.

## Run it

| | |
|---|---|
| `Nokia808.bat` | the Nokia 808 PureView |
| `NokiaN8.bat` | the Nokia N8 |
| `Nokia808.bat --fresh` | the same, factory-fresh (**erases** what the phone has saved) |

The first start takes the longest. The phone's memory is kept in `build\drives\`. Close the window to switch it off.

- **Touch**: the mouse. The computer keyboard types on the phone.
- **Keys**: F8 menu, F2 call, F3 end, F4 power, F11 and F12 volume.
- **Internet**: in the phone, connect to the Wi-Fi network `PC-Internet` (open, no password). It goes through your PC.
- `python scripts\win\run.py --shot picture.png` saves the phone's screen.

## What does not work

- 808: the Camera application crashes. The firmware's language is Russian until you change it.
- N8: the FM radio application crashes; home-screen widgets are slow to load.
- WPA2 Wi-Fi was not tried, and sound was not checked by ear on the N8.
- The rest of the phones in the main README were not tried on Windows.

What was changed for Windows: `scripts/win/` (the build without containers, the launcher), QEMU's host bridge over TCP,
timer ticks that Windows delivers late, reloading the Wi-Fi driver, and the N8 profile for the Euro 2 / Germany firmware.
Workarounds are listed in [hacks.md](hacks.md), "Native Windows host".
