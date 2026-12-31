#!/usr/bin/env python3
"""The Symbian side of the build on Windows, without a container: what scripts/env.sh, build-hosttools.sh,
build-kernel.sh, build-syborg.sh and build-standins.sh do inside the squeeze image.

  python scripts/win/symbian.py config               Raptor configuration for this host
  python scripts/win/symbian.py hosttools            rcomp, elf2e32, checklib, rombuild, readimage
  python scripts/win/symbian.py sbs ARGS...          Raptor with the environment set, in the current directory
  python scripts/win/symbian.py kernel [udeb|urel]
  python scripts/win/symbian.py syborg [udeb|urel]   ($SYBORG_BASEPORT)
  python scripts/win/symbian.py standins [udeb|urel] [DEVICE] [ROMVAR]
  python scripts/win/symbian.py gcebe [DEVICE]       the composition blob (src/gcebe)

Differences from the container build: CSL 2012.03-42 (GCC 4.6.3, the only native Windows arm-none-symbianelf
build of sources.lock) instead of GCC 4.4.1, used through the same `gcce4_4_1` Raptor variant; MSYS2 for the
coreutils Raptor calls; its 32-bit GCC for the host tools (32-bit only sources).
"""
import json, os, re, shutil, struct, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
E = os.path.join(ROOT, 'build', 'epocroot')
LB = os.path.join(E, 'linux_build')
SBS = os.path.join(LB, 'sbsv2', 'raptor')
LOGS = os.path.join(ROOT, 'build', 'logs')
MSYS = os.environ.get('MSYS2_ROOT', r'C:\msys64')
PERL = os.environ.get('SBS_PERL', r'C:\Strawberry\perl\bin\perl.exe')
PY2 = os.path.join(ROOT, 'cache', 'py27', 'tools', 'python.exe')
GCCE = os.path.join(ROOT, 'build', 'toolchains', 'arm-2012.03', 'bin')
TOOLS = os.path.join(E, 'epoc32', 'tools')
CIA_FLAGS = '-O1 -fno-toplevel-reorder -fno-inline-functions-called-once -fno-ipa-pure-const -fno-ipa-reference -B' + \
    os.path.join(ROOT, 'build', 'hosttools', 'naked_as').replace('\\', '/') + '/'


def fwd(p):
    return p.replace('\\', '/')


def env():
    v = dict(os.environ)
    for k in ('PYTHONPATH', 'PYTHONHOME', 'MAKEFLAGS', 'SHELL'):
        v.pop(k, None)
    v.update(EPOCROOT=fwd(E) + '/', SBS_HOME=fwd(SBS), SBS_GCCE441BIN=fwd(GCCE), SBS_PYTHON=fwd(PY2),
             SBS_PERL=fwd(PERL), SBS_CYGWIN=fwd(MSYS) + '/usr', HOSTPLATFORM='win 32', HOSTPLATFORM_DIR='win32',
             SBS_GNUMAKE38=fwd(os.path.join(LB, 'imgtools', 'imaker', 'bin', 'mingw_make.exe')),
             SBS_GNUCPP=fwd(os.path.join(LB, 'sbsv2', 'cpp-raptor', 'win32', 'bin', 'cpp.exe')),
             SBS_BVCPP=fwd(os.path.join(LB, 'sbsv2', 'cpp-raptor', 'win32', 'bin', 'cpp.exe')),
             # the arguments are Windows paths already: no MSYS2 rewriting of /x options
             MSYS2_ARG_CONV_EXCL='*', MSYS_NO_PATHCONV='1', LC_ALL='C')
    v['PATH'] = os.pathsep.join([TOOLS, os.path.join(SBS, 'win32', 'bin'), GCCE, os.path.dirname(PERL),
                                 os.path.join(MSYS, 'usr', 'bin'), os.path.dirname(PY2),
                                 os.path.join(LB, 'sbsv2', 'cpp-raptor', 'win32', 'bin'),   # genexec.pl runs cpp
                                
                                 os.path.join(os.environ['SystemRoot'], 'System32'), os.environ['SystemRoot']])
    return v


def naked_as():
    """the `as` of naked_as.cpp, which CIA_FLAGS points the compiler to"""
    out = os.path.join(ROOT, 'build', 'hosttools', 'naked_as', 'as.exe')
    src, gxx = os.path.join(HERE, 'naked_as.cpp'), os.path.join(MSYS, 'mingw32', 'bin', 'g++.exe')
    if os.path.exists(out) and os.path.getmtime(out) > os.path.getmtime(src):
        return
    os.makedirs(os.path.dirname(out), exist_ok=True)
    real = fwd(os.path.join(os.path.dirname(GCCE), 'arm-none-symbianelf', 'bin', 'as.exe'))
    subprocess.run([gxx, '-O2', '-static', '-s', '-DREAL_AS="%s"' % real, src, '-o', out], check=True,
                   env=dict(os.environ, PATH=os.path.dirname(gxx) + os.pathsep + os.environ['PATH']))


def config():
    """the package's own Windows fixes (cross-plat-dev-utils/prep_env.pl) + the compiler and tool versions here"""
    naked_as()
    pf = os.path.join(LB, 'cross-plat-dev-utils', 'patch-files', 'windows')
    shutil.copyfile(os.path.join(pf, 'epoc32', 'sbs_config', 's60_sbs_config.xml'),
                    os.path.join(E, 'epoc32', 'sbs_config', 's60_sbs_config.xml'))
    shutil.copyfile(os.path.join(pf, '$SBS_HOME', 'lib', 'config', 'gcc.xml'), os.path.join(SBS, 'lib', 'config', 'gcc.xml'))
    for f, old, new in (('lib/config/variants.xml', 'versionResult="4.4.1"', 'versionResult="4.6.3"'),
                        ('lib/config/locations.xml', 'GNU sed version [3-9].*', '(GNU sed|\\(GNU sed\\)).* [3-9].*'),
                        # a bare linker option: GCC 4.4 passed it on, 4.6 does not know it
                        ('lib/config/gcce.xml', 'value="--start-group"', 'value="-Wl,--start-group"'),
                        ('lib/config/gcce.xml', 'value="--end-group"', 'value="-Wl,--end-group"'),
                        # at -O0 this GCC ends a naked function that returns a value with `mov r0, r3`: the kernel's empty
                        # ones that run on into the next (__e32_atomic_swp_ord32) then lose their first argument. Not at
                        # -O1; the rest keeps them in order, as they are, and calls to them alive
                        ('lib/config/gcce.xml', 'name="COMPILER_CIA_FLAGS" value="-marm"', 'name="COMPILER_CIA_FLAGS" value="-marm %s"' % CIA_FLAGS),
                        # this GCC keeps the unwinder in its own library
                        ('lib/config/gcce.xml', 'value="-lsupc++ -lgcc"', 'value="-lsupc++ -lgcc -lgcc_eh -lgcc"'),
                        ('python/raptor_data.py', 'GNU bash, version [34]', 'GNU bash, version [345]')):
        p = os.path.join(SBS, *f.split('/'))
        s = open(p, newline='', encoding='latin1').read()
        if old not in s and new not in s:
            raise SystemExit('%s: no %s' % (f, old))
        open(p, 'w', newline='', encoding='latin1').write(s.replace(old, new))
    exports()
    reveal_libgcc()
    # romnibus.pl on Windows runs epoc32/gcc/bin/cpp, which the PDK does not have: Raptor's GCC 4.4 one
    shutil.copytree(os.path.join(LB, 'sbsv2', 'cpp-raptor', 'win32'), os.path.join(E, 'epoc32', 'gcc'), dirs_exist_ok=True)
    # a genexec run without cpp leaves cut-off headers that make then takes as up to date
    for f in ('exec_enum.h', 'exec_user.h', 'kernel/exec_kernel.h'):
        p = os.path.join(E, 'epoc32', 'include', 'platform', *f.split('/'))
        if os.path.exists(p) and os.path.getsize(p) < 2000:
            os.remove(p)
    os.makedirs(LOGS, exist_ok=True)


# ekern.exe exports these from libgcc (eabi/ekernu.def)
LIBGCC_EXPORTS = {b'__aeabi_' + n for n in b'idivmod uidivmod ldivmod uldivmod lasr llsl llsr lmul lcmp ulcmp'.split()}


def reveal_libgcc():
    """GCC 4.6's libgcc has the EABI helpers with hidden visibility, so elf2e32 does not find the kernel's exports of
    them: make them visible (st_other in each member's symbol table, nothing else), as the helpers
    scripts/fix-toolchain-libgcc.sh builds for GCC 4.4.1 are"""
    top = os.path.join(os.path.dirname(GCCE), 'lib', 'gcc', 'arm-none-symbianelf', '4.6.3')
    for d in (top, os.path.join(top, 'softfp')):
        p = os.path.join(d, 'libgcc.a')
        b, pos, n = bytearray(open(p, 'rb').read()), 8, 0
        assert b[:8] == b'!<arch>\n'
        while pos + 60 <= len(b):
            size, o = int(bytes(b[pos + 48:pos + 58])), pos + 60
            if b[o:o + 4] == b'\x7fELF':
                shoff, = struct.unpack_from('<I', b, o + 32)
                shent, shnum = struct.unpack_from('<HH', b, o + 46)
                sh = [struct.unpack_from('<10I', b, o + shoff + i * shent) for i in range(shnum)]
                for h in sh:
                    if h[1] != 2:			# SHT_SYMTAB
                        continue
                    names = o + sh[h[6]][4]
                    for e in range(o + h[4], o + h[4] + h[5], 16):
                        a = names + struct.unpack_from('<I', b, e)[0]
                        if bytes(b[a:b.index(0, a)]) in LIBGCC_EXPORTS and b[e + 13] & 3 == 2:
                            b[e + 13] &= ~3
                            n += 1
            pos = o + size + (size & 1)
        if n:
            open(p, 'wb').write(b)
            print('%s: %d symbols made visible' % (p, n))


def exports():
    """fix_tool_exports.pl: the package's build scripts and extension makefiles over the PDK's older ones"""
    for d in ('sbsv1/abld', 'sbsv1/buildsystem', 'imgtools/romtools'):
        g, linux = os.path.join(LB, *d.split('/'), 'group'), False
        for l in open(os.path.join(g, 'bld.inf'), encoding='latin1'):
            l = l.split('//IMK')[0].strip()
            if l.startswith('#ifdef TOOLS2_LINUX'):
                linux = True
            elif l.startswith('#endif'):
                linux = False
            m = re.match(r'(\.\./\S+)\s+(?:EPOCROOT_EXPORT_PATH\(|/)(epoc32/[^\s)]+)', l)
            if m and not linux:
                dst = os.path.join(E, *m.group(2).split('/'))
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                shutil.copyfile(os.path.normpath(os.path.join(g, m.group(1))), dst)
    # defined(%hash) and defined(@array): an error since Perl 5.22, the plain variable is the same test
    for d in ('tools', 'rom/tools'):
        for f in os.listdir(os.path.join(E, 'epoc32', *d.split('/'))):
            if f.lower().endswith(('.pl', '.pm')):
                p = os.path.join(E, 'epoc32', *d.split('/'), f)
                s = open(p, newline='', encoding='latin1').read()
                r = re.sub(r'\bdefined\s*\(\s*([@%]\$?[\w:]+)\s*\)', r'(\1)', s)
                r = re.sub(r'\bdefined\s+([@%]\$?[\w:]+)', r'\1', r)
                r = re.sub(r'\bdefined\s*%\{(\$\w+\{\$\w+\})\}', r'%{\1 || {}}', r)
                if r != s:
                    open(p, 'w', newline='', encoding='latin1').write(r)


def mmp_sources(mmp, drop=()):
    """SOURCEPATH/SOURCE/USERINCLUDE of a tools2 .mmp -> (files, include dirs)"""
    d, sp, src, inc, skip = os.path.dirname(mmp), None, [], [], False
    for l in open(mmp, encoding='latin1'):
        l = re.sub(r'//.*', '', l).strip()
        if l.startswith('#ifdef TOOLS2_LINUX'):
            skip = True
        elif l.startswith('#else') or l.startswith('#endif'):
            skip = False
        if skip or not l or l[0] in '#*':
            continue
        w = l.split()
        k, a = w[0].lower(), [x.replace('\\', '/') for x in w[1:]]
        if k == 'sourcepath':
            sp = os.path.normpath(os.path.join(d, a[0]))
        elif k == 'source':
            src += [os.path.join(sp, x) for x in a if x not in drop]
        elif k in ('userinclude', 'systeminclude'):
            inc += [os.path.normpath(os.path.join(d, x)) for x in a]
    return src, inc


def hosttools():
    gxx = os.path.join(MSYS, 'mingw32', 'bin', 'g++.exe')
    v = dict(os.environ, PATH=os.path.dirname(gxx) + os.pathsep + os.environ['PATH'])
    lib = os.path.join(LB, 'imgtools', 'imglib')
    extra = []
    for n in ('memmap', 'parameterfileprocessor', 'patchdataprocessor'):
        extra.append(mmp_sources(os.path.join(lib, 'group', n + '.mmp')))
    sis = mmp_sources(os.path.join(LB, 'imgtools', 'sisutils', 'group', 'sisutils.mmp'))
    rt = os.path.join(LB, 'imgtools', 'romtools')
    jobs = {'rcomp': ([mmp_sources(os.path.join(LB, 'bintools', 'rcomp', 'group', 'rcomp.mmp'))], []),
            'checklib': ([mmp_sources(os.path.join(LB, 'bintools', 'checklib', 'group', 'checklib.mmp'))], []),
            'elf2e32': ([mmp_sources(os.path.join(LB, 'e32tools', 'elf2e32', 'group', 'elf2e32.mmp'))], []),
            'rombuild': ([mmp_sources(os.path.join(rt, 'rombuild', 'rombuild.mmp'))] + extra, []),
            'readimage': ([mmp_sources(os.path.join(rt, 'group', 'readimage.mmp')), sis], ['-D__SUPPORT_ELF_FILES__'])}
    want = sys.argv[2:] or list(jobs)
    from concurrent.futures import ThreadPoolExecutor
    bad = 0
    for name in want:
        parts, defs = jobs[name]
        src = list(dict.fromkeys(os.path.normcase(s) for p in parts for s in p[0]))
        inc = list(dict.fromkeys(i for p in parts for i in p[1]))
        out = os.path.join(ROOT, 'build', 'hosttools', name)
        os.makedirs(out, exist_ok=True)
        base = [gxx, '-c', '-O2', '-std=gnu++11' if name == 'elf2e32' else '-std=gnu++98', '-fpermissive', '-w', '-fno-strict-aliasing', '-mno-ms-bitfields',
                # Raptor's gcc.xml CDEFS.WIN32 for a release build
                '-D__SYMBIAN32__', '-D__TOOLS__', '-D__TOOLS2__', '-D__EXE__', '-D__SUPPORT_CPP_EXCEPTIONS__',
                '-D__PRODUCT_INCLUDE__="%s/epoc32/include/variant/symbian_os.hrh"' % fwd(E), '-D_WIN32', '-DWIN32',
                '-D_WINDOWS', '-D__TOOLS2_WINDOWS__', '-DNDEBUG',
                '-include', os.path.join(HERE, 'hosttools_pre.h')] + (['-include', os.path.join(LB, 'cross-plat-dev-utils',
                'patch-files', 'windows', 'epoc32', 'include', 'gcc_mingw', 'gcc_mingw_3_4_2.h')] if name not in ('rcomp', 'checklib') else []) + defs
        base += ['-I' + os.path.join(HERE, 'include')] + ['-I' + i for i in inc if 'boostlibrary' not in i] + ['-I' + os.path.join(E, 'epoc32', 'include', x) for x in ('', 'platform')]

        def one(s):
            o = os.path.join(out, os.path.splitext(os.path.basename(s))[0] + '.o')
            r = subprocess.run(base + [s, '-o', o], env=v, capture_output=True, text=True, errors='replace')
            return s, o, r
        with ThreadPoolExecutor(os.cpu_count()) as ex:
            res = list(ex.map(one, src))
        fail = [(s, r) for s, _o, r in res if r.returncode]
        for s, r in fail:
            print('!! %s %s\n%s' % (name, s, '\n'.join([l for l in r.stderr.splitlines() if 'error' in l][:6])))
        if fail:
            bad = 1
            continue
        exe = os.path.join(TOOLS, name + '.exe')
        r = subprocess.run([gxx, '-static', '-s', '-o', exe] + [o for _s, o, _r in res], env=v, capture_output=True, text=True)
        print(name, 'ok' if not r.returncode else 'LINK FAILED\n' + r.stderr[-3000:])
        bad |= bool(r.returncode)
    return bad


def sbs(args, cwd=None, out=None):
    # --tries: this GCC build crashes at random on current Windows (3% of the runs of some files, half of estart.cpp's;
    # not its garbage collector: the same with it off); a run that succeeds always gives the same object
    cmd = [PY2, os.path.join(SBS, 'python', 'raptor_start.py'), '--tries=60'] + args
    f = open(out, 'w') if out else None
    return subprocess.run(cmd, cwd=cwd, env=env(), stdout=f, stderr=subprocess.STDOUT if f else None).returncode


def device(*a, **kw):
    r = subprocess.run([sys.executable, '-I', os.path.join(ROOT, 'tools', 'device.py')] + list(a),
                       stdout=subprocess.PIPE, stderr=kw.get('stderr'), text=True, encoding='utf-8')
    if r.returncode and not kw.get('ok'):
        raise SystemExit('device.py %s failed' % ' '.join(a))
    return r.stdout if not r.returncode else ''


def value(key, default=''):
    s = device('get', key, ok=True, stderr=subprocess.DEVNULL).strip()
    return json.loads(s) if s[:1] in ('[', '"', '{') else (s or default)


def put(path, text):
    with open(path, 'w', newline='\n', encoding='utf-8') as f:
        f.write(text)


def errors(log, n=20):
    """the failures in a Raptor log: compiler/linker messages and failed recipes"""
    out = []
    if os.path.exists(log):
        for l in open(log, encoding='latin1'):
            if re.search(r"<error|: (fatal )?error|undefined reference|<status exit='failed'", l):
                out.append(l.rstrip()[:300])
    print('   %s: %d error lines' % (os.path.basename(log), len(out)))
    for l in out[:n]:
        print('     ' + l)
    return len(out)


JOBS = str(os.cpu_count() or 4)
# package_definition.xml without the test suites the ROM has nothing from (e32test, f32test, basesvs) and the
# template variant; e32utils stays: profiler.exe and sampler.ldd are in the baseport's ROM
UNITS = '''kernel/eka kerneltest/e32utils/group kernel/eka/drivers/ethernet kernel/eka/drivers/soundsc
kernel/eka/drivers/ecomm kernel/eka/drivers/locmedia kernel/eka/drivers/debug/group kernel/eka/drivers/trace
kernel/eka/drivers/camerasc kernel/eka/drivers/display kernel/eka/drivers/usbc kernel/eka/drivers/usbho/usbdescriptors
kernel/eka/drivers/usbho/usbdi_utils kernel/eka/drivers/media kernel/eka/drivers/bsp kernel/eka/euser
kernel/eka/compsupp userlibandfileserver/fileserver/group userlibandfileserver/fileserver/estart
userlibandfileserver/fileserver/automounter userlibandfileserver/domainmgr/group userlibandfileserver/fileserver/srofs
userlibandfileserver/fileserver/smassstorage userlibandfileserver/fileserver/shostmassstorage
userlibandfileserver/fileserver/sfat32 userlibandfileserver/fileserver/sfat userlibandfileserver/fileserver/scomp
halservices/hal kernel/eka/ewsrv userlibandfileserver/fileserver/etshell'''.split()


def kernel(var='udeb', *extra):
    cfg, k = 'arm.v5.%s.gcce4_4_1.surge' % var, os.path.join(E, 'sf', 'os', 'kernelhwsrv')
    log = os.path.join(LOGS, 'kernel-ksrt-%s.log' % var)
    print('>> [1/2] kernel-side runtime (ksrt_gcce)', flush=True)
    sbs(['-c', cfg, '-f', log] + list(extra), os.path.join(k, 'kernel', 'eka', 'compsupp', 'gcce'), log + '.out')
    errors(log)
    log = os.path.join(LOGS, 'kernel-pkg-%s.log' % var)
    print('>> [2/2] kernelhwsrv', flush=True)
    b = [x for u in UNITS for x in ('-b', u + '/bld.inf')]
    sbs(b + ['-c', cfg, '-k', '-j', JOBS, '-f', log] + list(extra), k, log + '.out')
    errors(log, 40)
    rel, bad = os.path.join(E, 'epoc32', 'release', 'armv5', var), 0
    for f in ('euser_v5.dll', 'efile.exe', 'efsrv.dll', 'eshell.exe', 'ewsrv.exe', 'econs.dll',
              'elocal.fsy', 'domainsrv.exe'):
        p = os.path.join(rel, f)
        print('   %-20s %s' % (f, os.path.getsize(p) if os.path.exists(p) else 'MISSING'))
    return bad


def syborg(var='udeb', *extra):
    bp = os.environ.get('SYBORG_BASEPORT') or 'syborg'
    d = os.path.join(E, 'sf', 'adapt', 'qemu', 'baseport', bp)
    put(os.path.join(d, 'keyboard', 'syborg_keyboard_map.h'), device('gen', 'keymap-header'))
    log = os.path.join(LOGS, '%s-%s.log' % (bp, var))
    img = os.path.join(E, 'epoc32', 'rom', '%s_tshell_ARMV5_%s.img' % (bp, var))
    if os.path.exists(img):
        os.remove(img)
    if bp != 'syborg' and not os.path.exists(os.path.join(E, 'epoc32', 'rom', 'syborg', 'estart.txt')):
        # the variants' kernel.iby takes estart.txt from the base board's exports
        sbs(['-c', 'arm.v5.%s.gcce4_4_1.surge' % var, '-f', os.path.join(LOGS, 'syborg-export.log'), 'EXPORT'],
            os.path.join(os.path.dirname(d), 'syborg'), os.path.join(LOGS, 'syborg-export.out'))
    print('>> %s baseport + ROM' % bp, flush=True)
    sbs(['-c', 'arm.v5.%s.gcce4_4_1.surge' % var, '-j', JOBS, '-f', log] + list(extra), d, log + '.out')
    errors(log, 40)
    print(img, os.path.getsize(img) if os.path.exists(img) else 'NOT produced')
    return 0 if os.path.exists(img) else 1


def standins(var='udeb', dev='', romvar=''):
    if dev:
        os.environ['SYBORG_DEVICE'] = dev
    ddir = os.path.join(ROOT, device('paths', 'dir').strip())
    gen = os.path.join(ddir, 'gen')
    os.makedirs(gen, exist_ok=True)
    put(os.path.join(gen, 'bld.inf'), device('gen', 'standins-bldinf'))
    os.environ['SYBORG_ROM_VARIANT'] = romvar
    oby = device('gen', 'standins-oby')
    del os.environ['SYBORG_ROM_VARIANT']
    put(os.path.join(gen, 'standins.oby.txt'), oby)
    omit = [x.lower() for x in value('kernel.omit_baseport', [])]
    lcd, bp = value('kernel.lcd.target'), value('kernel.baseport', 'syborg')
    pad = None
    if value('kernel.place') == 'after-firmware':
        pad = os.path.join(gen, 'pad.bin')
        with open(pad, 'wb') as f:
            f.truncate(os.path.getsize(os.path.join(ROOT, device('paths', 'core_flat').strip())))
    dst = os.path.join(E, 'sf', 'adapt', 'qemu', 'baseport', bp, 'standins')
    shutil.rmtree(dst, ignore_errors=True)
    shutil.copytree(os.path.join(ROOT, 'src', 'standins'), dst)
    shutil.copyfile(os.path.join(gen, 'bld.inf'), os.path.join(dst, 'bld.inf'))
    log = os.path.join(LOGS, 'standins-%s-%s.log' % (bp, var))
    sbs(['-b', 'bld.inf', '-c', 'arm.v5.%s.gcce4_4_1.surge' % var, '-j', JOBS, '-f', log], dst, log + '.out')
    if errors(log):
        return 1
    rel = fwd(os.path.join(E, 'epoc32', 'release', 'armv5', var))
    src = open(os.path.join(E, 'epoc32', 'rom', bp, '%s_tshell_ARMV5_%s_rom.oby' % (bp, var)), encoding='latin1').read()
    varid = re.search(r'device\[(0x[0-9a-f]*)\]', src).group(1)
    ours = []
    for l in oby.splitlines():
        w = l.split()
        if w:
            kind, f, ext = w[:3]
            ours.append('%s[%s]=\t%s/_%s_%s.%s\t\\sys\\bin\\%s.%s'
                        % (kind, varid, rel, bp, f, ext, w[3] if len(w) > 3 else f, ext))
    out = os.path.join(ROOT, 'build', 'rom-hybrid')
    os.makedirs(out, exist_ok=True)
    name, res, done = '%s_hybrid_kernel_ARMV5_%s' % (bp, var), [], False
    # rombuild lays files out in obey order: the stand-ins go right after the first device[] line (build-standins.sh)
    for l in src.splitlines():
        if any('\\sys\\bin\\' + o in l.lower() for o in omit):
            continue
        if l.startswith('romname='):
            l = 'romname=%s.img' % name
        elif pad and l.startswith('romsize='):
            l = 'romsize=0x4000000'
        elif lcd and '_%s_lcd.dll' % bp in l:
            l = l.replace('_%s_lcd.dll' % bp, '_%s_%s.dll' % (bp, lcd), 1)
        res.append(l)
        if pad and l.startswith('files='):
            res.append('data=%s\t\\sys\\data\\romcompose.pad' % fwd(pad))
        if l.startswith('device[') and not done:
            res += ours
            done = True
    put(os.path.join(out, name + '.oby'), '\n'.join(res) + '\n')
    img = os.path.join(out, name + '.img')
    if os.path.exists(img):
        os.remove(img)
    r = subprocess.run([os.path.join(TOOLS, 'rombuild.exe'), name + '.oby'], cwd=out, env=env(), capture_output=True, text=True, errors='replace')
    put(os.path.join(out, name + '.rombuild.log'), r.stdout + r.stderr)
    if r.returncode or not os.path.exists(img):
        print((r.stdout + r.stderr)[-3000:])
        return 1
    k = os.path.join(ddir, 'kernel-side%s.img' % ('-' + romvar if romvar else ''))
    shutil.copyfile(img, k)
    print(k, os.path.getsize(k))
    return 0


def gcebe(dev=''):
    """src/gcebe/build.sh with the 2012.03 GCC (4.6.3: gnu1x is its name for gnu11)"""
    if dev:
        os.environ['SYBORG_DEVICE'] = dev
    here, gcc = os.path.join(ROOT, 'src', 'gcebe'), os.path.join(GCCE, 'arm-none-symbianelf-')
    if value('composition.impl') != 'gcebe':
        raise SystemExit('profile has no [composition] impl = "gcebe"')
    base, rot = '0x%x' % int(value('composition.blob_addr'), 0), value('composition.rotations')
    sys.path.insert(0, os.path.join(ROOT, 'tools'))
    import device as d
    prof = d.load(os.environ.get('SYBORG_DEVICE') or None)
    out = os.path.join(d.paths(prof)['dir'], 'gcebe')
    gen, elf = os.path.join(out, 'gen'), os.path.join(out, 'gcebe.elf')
    os.makedirs(gen, exist_ok=True)
    patches = d.device_file(prof, d.get(prof, 'composition.patches'))
    os.makedirs(os.path.dirname(patches), exist_ok=True)
    glue = [sys.executable, '-I', os.path.join(ROOT, 'tools', 'blob_glue.py')]

    def run(*a, **kw):
        return subprocess.run(list(a), check=True, **kw)
    run(*glue, 'imports', '--list', d.device_file(prof, d.get(prof, 'composition.imports')),
        '--asm', os.path.join(gen, 'imports.S'), '--header', os.path.join(gen, 'rom_imports.h'))
    o, io = os.path.join(gen, 'gcebe.o'), os.path.join(gen, 'imports.o')
    arch = ['-march=armv5t', '-mfloat-abi=soft']
    run(gcc + 'gcc', '-c', '-marm', *arch, '-O2', '-std=gnu1x', '-ffreestanding', '-fno-builtin', '-fno-common',
        '-fno-unwind-tables', '-fno-asynchronous-unwind-tables', '-ffunction-sections', '-fdata-sections', '-Wall',
        '-Wextra', '-Wno-unused-parameter', '-I' + out, *(['-DGCEBE_ROTATIONS=' + rot] if rot else []),
        '-o', o, os.path.join(here, 'gcebe.c'))
    run(gcc + 'as', '-march=armv5t', '-o', io, os.path.join(gen, 'imports.S'))
    lib = run(gcc + 'gcc', *arch, '-print-libgcc-file-name', capture_output=True, text=True).stdout.strip()
    run(gcc + 'ld', '-nostdlib', '--no-undefined', '-T', os.path.join(here, 'gcebe.ld'), '--defsym', 'GCEBE_BASE=' + base,
        '--gc-sections', '-Map', os.path.join(out, 'gcebe.map'), '-o', elf, o, io, lib)
    run(gcc + 'objcopy', '-O', 'binary', elf, os.path.join(out, 'gcebe.bin'))
    put(os.path.join(out, 'gcebe.addr'), base + '\n')
    run(*glue, 'rebind', '--elf', elf, '--out', patches, *d.get(prof, 'composition.rebind'),
        env=dict(os.environ, BLOB_NM=gcc + 'nm'))
    print('gcebe: %d bytes at %s' % (os.path.getsize(os.path.join(out, 'gcebe.bin')), base))
    return 0

if __name__ == '__main__':
    c = sys.argv[1]
    if c == 'config':
        config()
    elif c == 'hosttools':
        sys.exit(hosttools())
    elif c == 'sbs':
        sys.exit(sbs(sys.argv[2:]))
    elif c in ('kernel', 'syborg', 'standins', 'gcebe'):
        os.makedirs(LOGS, exist_ok=True)
        sys.exit({'kernel': kernel, 'syborg': syborg, 'standins': standins, 'gcebe': gcebe}[c](*sys.argv[2:]))
    else:
        raise SystemExit('unknown step ' + c)
