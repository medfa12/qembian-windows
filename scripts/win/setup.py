#!/usr/bin/env python3
"""qembian on native Windows, from a clone to a phone in a window. No firmware is included or downloaded.

  python scripts/win/setup.py tools                    everything that is not the phone: sources, compilers, the
                                                       kernel and QEMU
  python scripts/win/setup.py phone 808 FIRMWARE       a Nokia 808 PureView from your own flash files (.fpsx):
  python scripts/win/setup.py phone n8  FIRMWARE       or a Nokia N8. FIRMWARE is a directory or an archive

Then Nokia808.bat or NokiaN8.bat. Steps already done are skipped; `tools STEP...` does only those again (STEPS below).
docs/windows.md has the prerequisites and the firmware files.
"""
import hashlib, os, shutil, subprocess, sys, time, zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
MSYS = os.environ.get('MSYS2_ROOT', r'C:\msys64')
PERL = os.environ.get('SBS_PERL', r'C:\Strawberry\perl\bin\perl.exe')
E = os.path.join(ROOT, 'build', 'epocroot')
U = 'mingw-w64-ucrt-x86_64-'
PACKAGES = ['patch', 'bison', 'flex', 'make', 'diffutils', 'tar', 'mingw-w64-i686-gcc'] + [U + n for n in (
    'gcc', 'python', 'python-setuptools', 'python-pip', 'ninja', 'pkgconf', 'glib2', 'pixman', 'SDL2', 'gtk3',
    'libslirp', 'dtc', 'ffmpeg', 'libepoxy', 'angleproject', 'arm-none-eabi-gcc')]
# of sources.lock: the ones the Windows build uses
GIT = ('oss.FCL.sf.os.kernelhwsrv', 'oss.FCL.sf.adapt.Qemu', 'oss.FCL.sf.os.graphics', 'oss.FCL.interim.SFTools.LinuxBuild')
FILES = ('PDK_4_0a.zip', 'Gcce4.6.3.zip', 'qemu-11.1.3.tar.xz')
# Python 2.7 for Raptor, the Symbian build system
PY27 = ('python2.2.7.18.nupkg', 'https://www.nuget.org/api/v2/package/python2/2.7.18',
        'c8df5bd4c103f37a946e94f942a5625cdd84665ee160bbcc57af93857c892e22')
# argument -> profile, ROM variant, its image. The 808's variant leaves out the plug-ins of host services that only the
# Linux host bridge has
PHONES = {'808': ('nokia-808-rm807', 'windows', 'hybrid-windows.img', 'Nokia808.bat'),
          'n8': ('nokia-n8-rm596-v111-euro2', None, 'hybrid.img', 'NokiaN8.bat')}


def say(s):
    print('>>', s, flush=True)


def p(*a):
    return os.path.join(ROOT, *a)


def run(*cmd, **kw):
    if subprocess.run(list(cmd), cwd=kw.pop('cwd', ROOT), **kw).returncode:
        raise SystemExit('failed: ' + subprocess.list2cmdline(cmd))


def py(*a):
    run(sys.executable, *a)


def bash(script, *a):
    """a script of this repository in the MSYS2 UCRT64 shell"""
    env = dict(os.environ, MSYSTEM='UCRT64', CHERE_INVOKING='1', WIN_PYTHON=sys.executable.replace('\\', '/'))
    run(os.path.join(MSYS, 'usr', 'bin', 'bash.exe'), '-l', p(*script.split('/')).replace('\\', '/'), *a, env=env)


def sha256(f):
    with open(f, 'rb') as s:
        return hashlib.file_digest(s, 'sha256').hexdigest()


def lock():
    for l in open(p('sources.lock'), encoding='utf-8'):
        w = l.split()
        if len(w) == 4 and w[0] in ('git', 'file'):
            yield w


def host():
    if os.name != 'nt':
        raise SystemExit('this is for Windows; on Linux follow README.md')
    if sys.version_info < (3, 11):
        raise SystemExit('Python 3.11 or newer is needed')
    if ' ' in ROOT or not ROOT.isascii() or len(ROOT) > 60:
        raise SystemExit('the build needs a short path without spaces, such as C:\\qembian: ' + ROOT)
    try:
        import py7zr		# noqa: F401
    except ImportError:
        raise SystemExit('a Python module is missing:  python -m pip install py7zr')
    if not shutil.which('git'):
        raise SystemExit('Git for Windows is missing: https://git-scm.com')
    if not os.path.exists(PERL):
        raise SystemExit('Strawberry Perl is missing (%s; $SBS_PERL overrides): https://strawberryperl.com' % PERL)
    pacman = os.path.join(MSYS, 'usr', 'bin', 'pacman.exe')
    if not os.path.exists(pacman):
        raise SystemExit('MSYS2 is not in %s ($MSYS2_ROOT overrides): https://www.msys2.org' % MSYS)
    miss = subprocess.run([pacman, '-T'] + PACKAGES, capture_output=True, text=True).stdout.split()
    if miss:
        raise SystemExit('MSYS2 packages are missing; in an MSYS2 window:\n\n  pacman -S --needed ' + ' '.join(miss) + '\n')
    crlf = open(p('scripts', 'build-qemu-modern.sh'), 'rb').readline().endswith(b'\r\n')
    if crlf:
        raise SystemExit('this clone has Windows line endings, which the build cannot use. Clone again with\n\n'
                         '  git clone -c core.autocrlf=false URL\n')


# ---------------------------------------------------------------- tools

def fetch():
    os.makedirs(p('external'), exist_ok=True)
    os.makedirs(p('downloads'), exist_ok=True)
    want = [(n, u, h) for k, n, u, h in lock() if k == 'file' and n in FILES] + [PY27]
    for k, name, url, rev in lock():
        d = p('external', name)
        if k != 'git' or name not in GIT:
            continue
        if not os.path.isdir(os.path.join(d, '.git')):
            run('git', 'init', '-q', d)
            for k, v in (('core.autocrlf', 'false'), ('core.longpaths', 'true')):
                run('git', '-C', d, 'config', k, v)
        if subprocess.run(['git', '-C', d, 'cat-file', '-e', rev + '^{commit}'], capture_output=True).returncode:
            say('fetching ' + name)
            run('git', '-C', d, 'fetch', '-q', '--depth', '1', url, rev)		# only the pinned commit
        run('git', '-C', d, '-c', 'advice.detachedHead=false', 'checkout', '-q', rev)
    for name, url, h in want:
        f = p('downloads', name)
        if os.path.exists(f) and sha256(f) == h:
            continue
        say('downloading %s' % url)
        run('curl.exe', '-fL', '--retry', '20', '--retry-all-errors', '--retry-delay', '3', '-C', '-', '--progress-bar',
            '-o', f + '.part', url)
        if sha256(f + '.part') != h:
            os.remove(f + '.part')
            raise SystemExit('%s: wrong SHA-256; run this again' % name)
        os.replace(f + '.part', f)


def compilers():
    """CodeSourcery's 2012.03 GCC for Symbian (the one native Windows build of it) and Python 2.7"""
    gcc = p('build', 'toolchains', 'arm-2012.03')
    if not os.path.isdir(gcc):
        say('unpacking the ARM compiler')
        c = p('cache', 'gcce463')
        os.makedirs(c, exist_ok=True)
        os.makedirs(p('build', 'toolchains'), exist_ok=True)
        with zipfile.ZipFile(p('downloads', 'Gcce4.6.3.zip')) as z:
            n = [x for x in z.namelist() if x.endswith('i686-mingw32.tar.bz2')][0]
            t = os.path.join(c, os.path.basename(n))
            with z.open(n) as s, open(t, 'wb') as d:
                shutil.copyfileobj(s, d)
        import tarfile
        with tarfile.open(t) as a:
            a.extractall(p('build', 'toolchains'), filter='data')
    if not os.path.exists(p('cache', 'py27', 'tools', 'python.exe')):
        say('unpacking Python 2.7')
        with zipfile.ZipFile(p('downloads', PY27[0])) as z:
            z.extractall(p('cache', 'py27'))


def epocroot():
    py('scripts/win/setup_epocroot.py')		# no -I: py7zr may be in the user's own site-packages
    py('-I', 'scripts/win/symbian.py', 'config')
    py('-I', 'scripts/win/symbian.py', 'hosttools')


def kernel():
    # the exec tables of every Symbian version the kernel can pose as (tools/device.py build does this as well)
    k = 'build/epocroot/sf/os/kernelhwsrv/kernel/eka/kernel/'
    ps = [x for x in sorted(os.listdir(p('personalities'))) if os.path.isfile(p('personalities', x, 'exec.map'))]
    py('-I', 'tools/personality/gen_exec_map.py', k + 'execs.txt', k + 'execpers_map.h',
       *['%s=personalities/%s/exec.map' % (x, x) for x in ps])
    py('-I', 'scripts/win/symbian.py', 'kernel')
    if not all(map(os.path.exists, KERNEL)):
        raise SystemExit('the kernel did not build; see build/logs/kernel-*.log')


def qemu():
    bash('scripts/win/qemu.sh')


# the board's own part of the kernel (ekern.exe) is built with each phone
KERNEL = [os.path.join(E, 'epoc32', 'release', 'armv5', 'udeb', f) for f in
          ('ksrt_gcce.lib', 'euser_v5.dll', 'efile.exe', 'efsrv.dll', 'elocal.fsy', 'domainsrv.exe', 'ewsrv.exe', 'eshell.exe')]
STEPS = {
    'fetch': (fetch, lambda: all(os.path.exists(p('downloads', f)) for f in FILES + PY27[:1])
              and all(os.path.isdir(p('external', g, '.git')) for g in GIT)),
    'compilers': (compilers, lambda: os.path.isdir(p('build', 'toolchains', 'arm-2012.03'))
                  and os.path.exists(p('cache', 'py27', 'tools', 'python.exe'))),
    'epocroot': (epocroot, lambda: os.path.exists(os.path.join(E, 'epoc32', 'tools', 'readimage.exe'))),
    'kernel': (kernel, lambda: all(map(os.path.exists, KERNEL))),
    'qemu': (qemu, lambda: os.path.exists(p('build', 'qemu-modern', 'install', 'qemu-system-arm.exe'))),
}


def tools(names):
    for n in names:
        if n not in STEPS:
            raise SystemExit('no step %r: %s' % (n, ', '.join(STEPS)))
    for n, (step, done) in STEPS.items():
        if n in names or not names and not done():
            say(n)
            t = time.time()
            step()
            say('%s finished in %d s' % (n, time.time() - t))


# ---------------------------------------------------------------- phone

def phone(name, firmware):
    if name not in PHONES:
        raise SystemExit('which phone? ' + ', '.join(PHONES))
    if [n for n, (_s, done) in STEPS.items() if not done()]:
        raise SystemExit('first: python scripts/win/setup.py tools')
    dev, variant, image, bat = PHONES[name]
    os.environ['SYBORG_DEVICE'] = dev
    say('your firmware -> roms/')
    py('-I', 'tools/fw/store.py', 'import', os.path.abspath(firmware))
    say('extracting it')
    py('-I', 'tools/fw/inventory.py', '--device', dev)
    say('graphics for this phone')
    py('-I', 'scripts/win/symbian.py', 'gcebe', dev)
    bash('scripts/win/khr.sh', dev)
    say('drivers and ROM')
    py('-I', 'tools/device.py', 'build', dev, '--kernel', *(['--variant', variant] if variant else []))
    say('ready: start it with ' + bat)


if __name__ == '__main__':
    a = sys.argv[1:]
    if a[:1] == ['tools']:
        host()
        tools(a[1:])
        say('done; next: python scripts/win/setup.py phone 808|n8 FIRMWARE')
    elif a[:1] == ['phone'] and len(a) == 3:
        host()
        phone(a[1], a[2])
    else:
        raise SystemExit(__doc__)
