#!/usr/bin/env python3
"""scripts/win/run.py: a non-sparse 8 GB E: filled the owner's disk (2026-12-30); compact() must free it and keep every byte."""
import ctypes, hashlib, os, random, sys, tempfile, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'scripts', 'win'))


@unittest.skipUnless(os.name == 'nt', 'Windows only')
class Compact(unittest.TestCase):
    def used(self, p):
        f = ctypes.windll.kernel32.GetCompressedFileSizeW
        f.restype = ctypes.c_uint32
        hi = ctypes.c_uint32()
        return f(p, ctypes.byref(hi)) + (hi.value << 32)

    def test_same_bytes_less_disk(self):
        import run
        M = 1 << 20
        rnd = random.Random(1)
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, 'e.img')
            with open(p, 'wb') as f:			# data at the start, across a block border, one byte, an odd tail
                f.write(rnd.randbytes(3000) + bytes(5 * M))
                f.seek(9 * M - 100); f.write(rnd.randbytes(200))
                f.seek(20 * M + 12345); f.write(b'x')
                f.seek(40 * M); f.write(bytes(777))
            before = hashlib.sha256(open(p, 'rb').read()).digest()
            run.compact(p)
            self.assertEqual(hashlib.sha256(open(p, 'rb').read()).digest(), before)
            self.assertEqual(os.path.getsize(p), 40 * M + 777)
            self.assertLess(self.used(p), 6 * M)
            run.compact(p)				# a second time: nothing to do


if __name__ == '__main__':
    unittest.main()