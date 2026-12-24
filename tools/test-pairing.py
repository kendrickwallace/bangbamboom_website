#!/usr/bin/env python3
"""Check the page-pairing rule in render-reader.py.

    tools/test-pairing.py

With showCover the library pairs its pages as (0), (1,2), (3,4) ... so a
spread's left half has to land on an odd index, or the spread is split across
two openings. These cases cover the shapes the site's own two issues do not:
a book with no front cover, and a lone page in the middle.
"""
import sys, pathlib
from importlib.machinery import SourceFileLoader

rr = SourceFileLoader('rr', str(pathlib.Path(__file__).resolve().parent /
                                'render-reader.py')).load_module()

def openings(fl):
    """What the library shows: page 0 alone, then pairs."""
    out = [(0,)]
    for k in range(1, len(fl), 2):
        out.append(tuple(range(k, min(k + 2, len(fl)))))
    return out

def check(name, views, expect_blanks=None):
    fl = rr.flip_book_pages(views)
    bad = []
    for op in openings(fl):
        seen = {}
        for k in op:
            v = fl[k]
            if v['crop']:
                seen.setdefault(v['view'], []).append(v['crop'])
        for view, crops in seen.items():
            if len(crops) == 1:                 # half a spread, on its own
                bad.append(f'opening {op} shows only the {crops[0]!r} half of view {view}')
    blanks = [k for k, p in enumerate(fl) if p['src'] is None]
    hard = [k for k, p in enumerate(fl) if p['hard']]
    status = 'ok  ' if not bad else 'FAIL'
    print(f'  {status} {name}: {len(views)} views -> {len(fl)} pages, '
          f'blanks at {blanks or "none"}, stiff at {hard}')
    for b in bad:
        print('        ' + b)
    if expect_blanks is not None and blanks != expect_blanks:
        print(f'        expected blanks at {expect_blanks}, got {blanks}')
        bad.append('blank placement')
    return not bad

S = lambda n: {'src': f'{n}.jpg', 'label': n, 'pages': 2, 'kind': 'standard'}
O = lambda n, kind='standard': {'src': f'{n}.jpg', 'label': n, 'pages': 1, 'kind': kind}

cases = [
    ('cover + spreads + back cover (both site issues)',
     [O('c', 'cover')] + [S(i) for i in range(4)] + [O('b', 'back')], []),
    ('odd number of views',
     [O('c', 'cover')] + [S(i) for i in range(3)] + [O('b', 'back')], []),
    ('no front cover: spreads only',
     [S(i) for i in range(3)], [0]),
    ('a lone page in the middle',
     [O('c', 'cover'), S(0), O('mid'), S(1), O('b', 'back')], None),
    ('two lone pages in the middle',
     [O('c', 'cover'), S(0), O('m1'), O('m2'), S(1), O('b', 'back')], None),
    ('a single page only', [O('c', 'cover')], []),
    ('cover and back cover only',
     [O('c', 'cover'), O('b', 'back')], None),
]
print('page pairing:')
sys.exit(0 if all(check(*c) for c in cases) else 1)
