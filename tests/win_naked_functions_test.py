#!/usr/bin/env python3
"""GCC 4.6 adds instructions to naked functions (Windows build, scripts/win). Broke the 808's boot twice (2026-12-30):
`mov r0, r3` in the empty __e32_atomic_swp_ord32 & co. (fault before the first line of the log), `mov r3, r0` in
TDesC8::Mid(pos, len) (KERN-COMMON 19 in DProcess::Create). The flags and the `as` of CIA_FLAGS must leave only the
author's code."""
import os, subprocess, sys, tempfile, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'scripts', 'win'))
import symbian as S

SRC = '''struct P { int a; const void* b; };
#define N __attribute__((naked))
N P mid(const void*, int, int) { asm("cmp r3, #0"); asm("bx lr"); }
N int swp_rel(int*, int) {}
N int swp_ord(int*, int) { asm("swp r2, r1, [r0]"); asm("bx lr"); }
N int own(int) { asm("mov r3, r0"); asm("bl own2"); asm("mov r0, r3"); }
P plain(int x) { P p = { x, 0 }; return p; }
int call(int* p) { return swp_rel(p, 3); }
'''


@unittest.skipUnless(os.name == 'nt' and os.path.exists(os.path.join(S.GCCE, 'arm-none-symbianelf-g++.exe')), 'Windows build only')
class Naked(unittest.TestCase):
    def body(self, *extra):
        S.naked_as()
        with tempfile.TemporaryDirectory() as d:
            c, o = os.path.join(d, 'n.cpp'), os.path.join(d, 'n.o')
            open(c, 'w').write(SRC)
            for _ in range(60):		# this GCC crashes at random
                r = subprocess.run([os.path.join(S.GCCE, 'arm-none-symbianelf-g++.exe'), '-O0', '-march=armv5t', '-marm', *S.CIA_FLAGS.split(),
                                    *extra, '-c', c, '-o', o], capture_output=True, text=True)
                if not r.returncode:
                    break
            self.assertEqual(r.returncode, 0, r.stderr)
            t = subprocess.run([os.path.join(S.GCCE, 'arm-none-symbianelf-objdump.exe'), '-d', o], capture_output=True, text=True).stdout
        out, f = {}, None
        for l in t.splitlines():
            if l.endswith('>:'):
                f = l.split('<')[1][:-2]
                out[f] = []
            elif f and l.count('\t') >= 2:
                out[f].append(l.split('\t')[2])
        return t, out

    def check(self, *extra):
        text, f = self.body(*extra)
        self.assertEqual(f['_Z3midPKvii'], ['cmp', 'bx'], text)
        self.assertEqual(f['_Z7swp_ordPii'], ['swp', 'bx'], text)
        self.assertFalse(f.get('_Z7swp_relPii'), text)			# empty: runs on into swp_ord
        self.assertEqual(f['_Z3owni'], ['mov', 'bl', 'mov'], text)	# the author's own pair stays
        self.assertGreater(len(f['_Z5plaini']), 2, text)		# not naked: untouched
        self.assertTrue([i for i in f['_Z4callPi'] if i in ('b', 'bl')], text)	# the call to the empty one is not dropped

    def test_with_unwind_tables(self):
        self.check()

    def test_kernel_no_unwind_tables(self):
        self.check('-fno-exceptions', '-fno-unwind-tables')


if __name__ == '__main__':
    unittest.main()