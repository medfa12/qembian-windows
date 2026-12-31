#!/usr/bin/env python3
"""The ARMV5 import libraries and start-up objects of the PDK 4.0a, for scripts/win/khr.sh:  pdk_libs.py OUTDIR"""
import os, shutil, sys, zipfile
import py7zr

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
out = sys.argv[1]
os.makedirs(out, exist_ok=True)
with zipfile.ZipFile(os.path.join(ROOT, 'downloads', 'PDK_4_0a.zip')) as z:
    for part, want in (('lib', lambda n: n.endswith('.dso')), ('urel', lambda n: n.endswith(('/edll.lib', '/usrt4_0.lib')))):
        n = [x for x in z.namelist() if x.endswith('/binaries_armv5_%s.7z.zip' % part)][0]
        tmp = os.path.join(out, part + '.7z')
        with z.open(n) as s, open(tmp, 'wb') as d:
            shutil.copyfileobj(s, d)
        with py7zr.SevenZipFile(tmp) as a:
            names = [x for x in a.getnames() if want(x.lower())]
            print(part, len(names), flush=True)
        with py7zr.SevenZipFile(tmp) as a:
            a.extract(out, targets=names)
        os.remove(tmp)
