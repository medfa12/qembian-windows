#!/usr/bin/env python3
"""Run a composed ROM on the native qemu-system-arm.exe: scripts/run-modern.sh for Windows.

  python scripts/win/run.py [--device ID] [--headless] [--qmp PORT] [--serial-log F] [--fresh] [--rom F] [-- QEMU ARGS]
  python scripts/win/run.py --shot FILE.png [--qmp PORT]      a screenshot of a running phone (QMP screendump)

The board comes from the device profile (tools/device.py qemu-args). C: and E: are kept in build/drives/<id>/ and
made on the first run (--fresh: made again).
"""
import argparse, json, os, socket, subprocess, sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
QEMU = os.environ.get('SYBORG_QEMU') or os.path.join(ROOT, 'build', 'qemu-modern', 'install', 'qemu-system-arm.exe')
UCRT = os.path.join(os.environ.get('MSYS2_ROOT', r'C:\msys64'), 'ucrt64', 'bin')
DEV = [sys.executable, '-I', os.path.join(ROOT, 'tools', 'device.py')]


def qmp(port, *cmds):
    with socket.create_connection(('127.0.0.1', port), 10) as s:
        f = s.makefile('rw', encoding='utf-8', newline='\n')
        f.readline()
        out = []
        for c in ({'execute': 'qmp_capabilities'},) + cmds:
            f.write(json.dumps(c) + '\n')
            f.flush()
            while True:
                r = json.loads(f.readline())
                if 'return' in r or 'error' in r:
                    out.append(r)
                    break
        return out[1:]


def compact(path):
    """make a drive image sparse and give NTFS back its blocks of zeros (the 8 GB E: takes what is in it). Only blocks read
    as zero are released, so the content stays the same; nothing else may have the file open"""
    if os.stat(path).st_file_attributes & 0x200:		# FILE_ATTRIBUTE_SPARSE_FILE
        return
    import ctypes, msvcrt
    from ctypes import wintypes as w
    ctl = ctypes.WinDLL('kernel32', use_last_error=True).DeviceIoControl
    ctl.argtypes = [w.HANDLE, w.DWORD, w.LPVOID, w.DWORD, w.LPVOID, w.DWORD, ctypes.POINTER(w.DWORD), w.LPVOID]
    got, block = w.DWORD(), 1 << 20
    with open(path, 'r+b', buffering=0) as f:
        h, size = msvcrt.get_osfhandle(f.fileno()), os.path.getsize(path)
        if not ctl(h, 0x900c4, None, 0, None, 0, ctypes.byref(got), None):		# FSCTL_SET_SPARSE
            return

        def release(at, end):
            r = (ctypes.c_longlong * 2)(at, end)
            if not ctl(h, 0x980c8, r, 16, None, 0, ctypes.byref(got), None):	# FSCTL_SET_ZERO_DATA
                raise ctypes.WinError(ctypes.get_last_error())
        zero, start, at = bytes(block), None, 0
        while at < size:
            d = f.read(block)
            if not d:
                break
            if d == zero[:len(d)]:
                start = at if start is None else start
            elif start is not None:
                release(start, at)
                start = None
                f.seek(at + len(d))
            at += len(d)
        if start is not None:
            release(start, at)


def drive(dev, kind, path, fresh):
    if fresh and os.path.exists(path):
        os.remove(path)
    if not os.path.exists(path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        subprocess.run(DEV + ['drive-image', dev, '--kind', kind, '--out', path], check=True,
                       env=dict(os.environ, PATH=os.environ['PATH'] + os.pathsep + UCRT))
    compact(path)


def ports(kind, n):
    """n free ports of this machine"""
    ss = [socket.socket(socket.AF_INET, kind) for _ in range(n)]
    for s in ss:
        s.bind(('127.0.0.1', 0))
    r = [s.getsockname()[1] for s in ss]
    for s in ss:
        s.close()
    return r


def wifi(dd):
    """the phone's Wi-Fi (H-wlan-hostbridge, docs/hostbridge/wlan.md): hostbridged with the `wlan` service, whose networks
    are <drives>/wlan.json, and a NAT of QEMU's for what the phone sends -> (process, QEMU arguments)"""
    world = os.path.join(dd, 'wlan.json')
    if not os.path.exists(world):
        with open(world, 'w') as f:
            json.dump({'aps': [{'ssid': 'PC-Internet', 'bssid': '02:51:3e:00:00:02', 'channel': 1, 'security': 'open',
                                'rcpi': 180}]}, f, indent=1)
    (tcp,), (mine, qemu) = ports(socket.SOCK_STREAM, 1), ports(socket.SOCK_DGRAM, 2)
    log = os.path.join(ROOT, 'build', 'logs', 'hostbridge.log')
    p = subprocess.Popen([sys.executable, os.path.join(ROOT, 'tools', 'hostbridge', 'hostbridged.py'),
                          '--socket', '127.0.0.1:%d' % tcp, '--only', 'wlan', '--log', log],
                         env=dict(os.environ, HOSTBRIDGE_WLAN_WORLD=world, HOSTBRIDGE_WLAN_QEMU='udp:%d:%d' % (mine, qemu)),
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return p, ['-global', 'syborg-hostbridge.socket=127.0.0.1:%d' % tcp,
               '-netdev', 'user,id=wlanslirp,net=10.0.3.0/24,ipv6=off',
               '-netdev', 'dgram,id=wlandg,local.type=inet,local.host=127.0.0.1,local.port=%d,'
                          'remote.type=inet,remote.host=127.0.0.1,remote.port=%d' % (qemu, mine),
               '-netdev', 'hubport,id=wlanhp0,hubid=73,netdev=wlanslirp',
               '-netdev', 'hubport,id=wlanhp1,hubid=73,netdev=wlandg']


def main():
    argv, extra = sys.argv[1:], []
    if '--' in argv:
        i = argv.index('--')
        argv, extra = argv[:i], argv[i + 1:]
    a = argparse.ArgumentParser()
    a.add_argument('--device', default=os.environ.get('SYBORG_DEVICE') or 'nokia-808-rm807')
    a.add_argument('--headless', action='store_true')
    a.add_argument('--qmp', type=int, default=4488)
    a.add_argument('--serial-log')
    a.add_argument('--fresh', action='store_true')
    a.add_argument('--rom')
    a.add_argument('--shot')
    a.add_argument('--drives', help='the directory of C: and E: (default build/drives/ID)')
    a.add_argument('--no-net', action='store_true', help='no Wi-Fi')
    o = a.parse_args(argv)
    if o.shot:
        r = qmp(o.qmp, {'execute': 'screendump', 'arguments': {'filename': os.path.abspath(o.shot), 'format': 'png'}})
        print(r[0])
        return 'error' in r[0]
    d = json.loads(subprocess.run([sys.executable, '-I', '-c',
                                   'import sys, json; sys.path.insert(0, sys.argv[1]); import device as d; '
                                   'p = d.load(sys.argv[2]); x = d.paths(p); x["touch"] = d.get(p, "board.display.touch"); '
                                   'print(json.dumps(x, default=str))', os.path.join(ROOT, 'tools'), o.device],
                                  check=True, capture_output=True, text=True).stdout)
    # the ROM of the variant `windows` (no host bridge) when it has been built: device.py build ID --variant windows
    win = os.path.join(d['dir'], 'hybrid-windows.img')
    rom = o.rom or (win if os.path.exists(win) else d['rom'])
    if not os.path.exists(rom):
        raise SystemExit('no ROM: %s (tools/device.py build %s --kernel)' % (rom, o.device))
    dd = os.path.abspath(o.drives or os.path.join(ROOT, 'build', 'drives', o.device))
    c, e = (os.path.join(dd, n) for n in ('c.img', 'e.img'))
    drive(o.device, 'nvmem', c, o.fresh)
    drive(o.device, 'nvmem2', e, o.fresh)
    board = subprocess.run(DEV + ['qemu-args', o.device, '--rom', rom], check=True, capture_output=True, text=True).stdout
    show = 'gtk' + (',show-cursor=on' if d.get('touch') else '')
    args = [QEMU] + board.splitlines() + [
        '-kernel', rom, '-display', 'none' if o.headless else os.environ.get('QEMU_DISPLAY', show),
        '-serial', 'file:' + os.path.abspath(o.serial_log) if o.serial_log else 'stdio', '-monitor', 'none',
        '-drive', 'if=mtd,format=raw,file=' + c.replace(',', ',,'), '-drive', 'if=mtd,index=1,format=raw,file=' + e.replace(',', ',,'),
        '-dtb', d['dtb'], '-qmp', 'tcp:127.0.0.1:%d,server=on,wait=off' % o.qmp] + extra
    bridge, net = (None, []) if o.no_net else wifi(dd)
    args += net
    print('>>', subprocess.list2cmdline(args), file=sys.stderr, flush=True)
    try:
        return subprocess.run(args, env=dict(os.environ, PATH=UCRT + os.pathsep + os.environ['PATH'])).returncode
    finally:
        if bridge:
            bridge.kill()


if __name__ == '__main__':
    sys.exit(main())
