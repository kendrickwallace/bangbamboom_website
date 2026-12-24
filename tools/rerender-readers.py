#!/usr/bin/env python3
"""Re-render on-site readers from the current template, pictures untouched.

    tools/rerender-readers.py [slug ...]        (default: every issue)

Each issue's reader already carries its own manifest -- which picture, which
label, which kind, in reading order -- so a reader can be rebuilt from what is
on the site, without the export it came from. Use this after refreshing
tools/reader-template.html, and for an issue whose export is no longer on disk.

It reads the pictures' names from the old reader and does not re-encode them,
so the hashed filenames, and therefore every cached URL, stay as they are.
"""
import json, re, sys, pathlib
from importlib.machinery import SourceFileLoader

ROOT = pathlib.Path(__file__).resolve().parent.parent
rr = SourceFileLoader('rr', str(ROOT / 'tools' / 'render-reader.py')).load_module()

slugs = sys.argv[1:] or sorted(p.name for p in (ROOT / 'issues').iterdir() if p.is_dir())
fail = 0
for slug in slugs:
    path = ROOT / 'issues' / slug / 'reader.html'
    if not path.is_file():
        print(f'{slug}: no reader.html'); fail += 1; continue
    s = path.read_text(encoding='utf-8')
    m = re.search(r'const P=(\[.*?\]);const ASPECT=([0-9.]+)', s, re.S)
    if not m:
        print(f'{slug}: no manifest in reader.html'); fail += 1; continue
    views, aspect = json.loads(m.group(1)), float(m.group(2))
    fm = re.search(r'const FW=(\d+),FH=(\d+)', s)
    fw, fh = (int(fm.group(1)), int(fm.group(2))) if fm else (6625, 10188)

    tm = re.search(r'<title>(.*?)\s+—\s+(.*?)</title>', s)
    if not tm:
        print(f'{slug}: could not read the title and issue label'); fail += 1; continue
    title, label = tm.group(1), tm.group(2)

    for v in views:                       # the pictures must still be there
        if not (path.parent / v['src']).is_file():
            print(f'{slug}: missing {v["src"]}'); fail += 1; break
    else:
        path.write_text(rr.render(views, title, label, aspect, fw, fh), encoding='utf-8')
        print(f'{slug}: reader.html re-rendered — {title} / {label}, '
              f'{len(views)} views, aspect {aspect}')
sys.exit(1 if fail else 0)
