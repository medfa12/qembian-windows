#!/usr/bin/env python3
"""Windows counterpart of scripts/setup-epocroot.sh, without the container: assemble build/epocroot from the
pinned inputs (PDK 4.0a archives, external/ checkouts) and apply the kernel and baseport patches.

  python scripts/win/setup_epocroot.py unpack | sources | patch      (default: all three)

Needs: py7zr (unpack), GNU patch >= 2.7 from MSYS2 (patch; $PATCH overrides). The checkouts must have been made
with core.autocrlf=false: the patches carry each file's own line endings.
"""
import glob, hashlib, os, re, shutil, stat, subprocess, sys, zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
E = os.path.join(ROOT, 'build', 'epocroot')
PDK = os.path.join(ROOT, 'cache', 'pdk4.0a')
PATCH = os.environ.get('PATCH', r'C:\msys64\usr\bin\patch.exe')


def unpack():
    import py7zr
    os.makedirs(PDK, exist_ok=True)
    meta = os.path.join(PDK, 'release_metadata.xml')
    with zipfile.ZipFile(os.path.join(ROOT, 'downloads', 'PDK_4_0a.zip')) as z:
        for n in ('release_metadata.xml', 'binaries_epoc.7z.zip', 'tools_epoc.7z.zip'):
            dst = os.path.join(PDK, n)
            if not os.path.exists(dst):
                with z.open('pdk/PDK_4.0.a/' + n) as s, open(dst, 'wb') as d:
                    shutil.copyfileobj(s, d)
    text = open(meta, encoding='latin1').read()
    if os.path.isdir(os.path.join(E, 'epoc32', 'include')):
        return
    for a in ('binaries_epoc', 'tools_epoc'):
        p = os.path.join(PDK, a + '.7z.zip')
        want = re.search(r'md5checksum="([0-9a-fA-F]+)" name="%s"' % re.escape(a + '.7z.zip'), text).group(1)
        if hashlib.md5(open(p, 'rb').read()).hexdigest() != want.lower():
            raise SystemExit('md5 mismatch: ' + a)
        print('>> unpacking', a, flush=True)
        with py7zr.SevenZipFile(p) as z:
            z.extractall(E)


def sources():
    x = os.path.join(ROOT, 'external')
    for src, dst in (('oss.FCL.interim.SFTools.LinuxBuild', 'linux_build'),
                     ('oss.FCL.sf.os.kernelhwsrv', 'sf/os/kernelhwsrv'),
                     ('oss.FCL.sf.adapt.Qemu', 'sf/adapt/qemu'),
                     ('oss.FCL.sf.os.graphics/graphicshwdrivers/surfacemgr',
                      'sf/os/graphics/graphicshwdrivers/surfacemgr')):
        d = os.path.join(E, dst)
        if not os.path.isdir(d):
            print('>> copying', src, flush=True)
            shutil.copytree(os.path.join(x, src), d, ignore=shutil.ignore_patterns('.git'))


def apply(pkg, *dirs):
    pkg = os.path.join(E, pkg)
    stamp = os.path.join(pkg, '.patches-applied')
    done = set(open(stamp).read().split()) if os.path.exists(stamp) else set()
    ps = [p for d in dirs for p in glob.glob(os.path.join(ROOT, d, '*.patch'))]
    for p in sorted(ps, key=os.path.basename):
        n = os.path.basename(p)
        if n in done:
            continue
        # --binary: keep CR LF as it is on both sides
        r = subprocess.run([PATCH, '--binary', '-p1', '--forward', '-i', p], cwd=pkg, capture_output=True, text=True)
        if r.returncode:
            raise SystemExit('patch %s failed\n%s%s' % (n, r.stdout, r.stderr))
        print('   ' + n)
        with open(stamp, 'a', newline='\n') as f:
            f.write(n + '\n')


def patch():
    for d, _s, fs in os.walk(os.path.join(E, 'sf')):        # git objects are read-only on Windows
        for f in fs:
            p = os.path.join(d, f)
            if not os.stat(p).st_mode & stat.S_IWRITE:
                os.chmod(p, stat.S_IWRITE)
    apply('linux_build', 'patches/linux_build')
    apply('sf/os/kernelhwsrv', 'patches/kernelhwsrv/platform', 'patches/kernelhwsrv/policy', 'personalities/*/patches')
    apply('sf/os/kernelhwsrv', 'patches/kernelhwsrv/gcc46')      # the Windows ARM compiler is GCC 4.6.3
    apply('sf/adapt/qemu', 'patches/qemu-baseport')
    # the derived baseport variants, as setup-epocroot.sh
    for a in (['syborgmv', '--memmodel', 'moving', '--cpu', 'arm926'],
              ['syborgfx', '--memmodel', 'flexible', '--cpu', 'arm1176', '--unaligned'],
              ['syborg6k', '--memmodel', 'multiple', '--cpu', 'arm1176', '--unaligned']):
        subprocess.run([sys.executable, '-I', os.path.join(ROOT, 'tools', 'baseport_variant.py')] + a, check=True)


if __name__ == '__main__':
    for step in sys.argv[1:] or ['unpack', 'sources', 'patch']:
        {'unpack': unpack, 'sources': sources, 'patch': patch}[step]()
    print('ok')
