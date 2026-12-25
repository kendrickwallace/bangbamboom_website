#!/usr/bin/env python3
"""Bring the app's published reader across into this repo as a template.

    tools/refresh-reader-template.py <export>/reader/index.html

Writes tools/reader-template.html: the app's reader with the site's palette,
an Escape key that closes the overlay when the reader is in an iframe, and
placeholders where each issue's own manifest goes.

Run this when the app's reader changes. It asserts on every string it
rewrites, so if the app's template has moved on, this fails loudly and names
what no longer matches instead of silently producing a half-patched reader.

The StPageFlip library (MIT) is inlined in the app's reader, with its licence
notice above it; it comes across untouched and is served from this site, so a
reader never depends on a third party staying up.
"""
import re, sys, pathlib
import importlib.util

src = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else sys.exit(__doc__))
out = pathlib.Path(__file__).resolve().parent / 'reader-template.html'
s = src.read_text(encoding='utf-8')

def sub1(old, new, what):
    global s
    assert s.count(old) == 1, f'{what}: expected 1 match, found {s.count(old)}'
    s = s.replace(old, new)

# --- the library must really be here, and must be local -----------------
assert 'page-flip 2.0.7 (StPageFlip)' in s, 'page-flip 2.0.7 notice not found'
assert 'MIT License' in s, 'the MIT licence notice is missing'
assert 'St.PageFlip' in s, 'St.PageFlip is not constructed; is this the flip reader?'
for bad in re.findall(r'<(?:script|link)[^>]*(?:src|href)="(https?:)?//[^"]*"', s):
    sys.exit(f'refusing: the reader loads something off-site: {bad}')

# --- the site's palette -------------------------------------------------
for old, new, what in [
    ('background:#0d0d0f;color:#ddd', 'background:#14110E;color:#EFE9E0', 'page background'),
    ('background:#141417;border-top:1px solid #222',
     'background:#1C1814;border-top:2px solid #322B22', 'footer bar'),
    ('color:#999;font-size:13px', 'color:#A99E90;font-size:13px', 'footer text'),
    ('footer b{color:#eee}', 'footer b{color:#EFE9E0}', 'footer title'),
    ('border:1px solid #333;border-radius:6px;background:#222;color:#eee',
     'border:1px solid #322B22;border-radius:0;background:#241F19;color:#EFE9E0', 'turn buttons'),
    ('.turn:hover{background:#333}',
     '.turn:hover{background:#F07020;color:#14110E;border-color:#F07020}', 'turn button hover'),
]:
    sub1(old, new, 'palette/' + what)

# --- the manifest this issue will supply --------------------------------
# P: the views in reading order.  FL: one entry per page the library sees,
# which the app computes with the pairing rule and bakes in.
s, n = re.subn(r'const P=\[.*?\];const ASPECT=[0-9.]+;',
               'const P=__BBB_P__;const ASPECT=__BBB_ASPECT__;', s, count=1, flags=re.S)
assert n == 1, 'reader changed: the P/ASPECT manifest line was not found'
s, n = re.subn(r'const FL=\[.*?\];const FW=\d+,FH=\d+;',
               'const FL=__BBB_FL__;const FW=__BBB_FW__,FH=__BBB_FH__;', s, count=1, flags=re.S)
assert n == 1, 'reader changed: the FL/FW/FH line was not found'

# --- titles -------------------------------------------------------------
s, n = re.subn(r'<title>.*?</title>', '<title>__BBB_TITLE__ — __BBB_LABEL__</title>', s, count=1)
assert n == 1, 'reader changed: <title> not found'
s, n = re.subn(r'<b>[^<]*</b><span>Release \d+</span>',
               '<b>__BBB_TITLE__</b><span>__BBB_LABEL__</span>', s, count=1)
assert n == 1, 'reader changed: the footer title/release line was not found'

# --- a handle for the tests ----------------------------------------------
# The reader keeps its PageFlip instance in a closure, so nothing outside can
# ask it which page is open. The acceptance tests drive a real browser and need
# to; this exposes the instance and the page list, and nothing else. Both are
# plain UI objects, already derivable from the page source.
sub1('pf.loadFromHTML(els);size();',
     'pf.loadFromHTML(els);size();window.__pf=pf;window.__FLq=FL;',
     'test handle (pf.loadFromHTML anchor)')

# --- running in an iframe ------------------------------------------------
# Its own listener, not hung off the reader's, so Escape closes the overlay
# in the flip reader and in the no-animation fallback alike.
assert '__BBB_ESCAPE__' not in s
sub1('</body>',
     "<script>/* bangbamboom.com: in the site's overlay, Escape closes it. */\n"
     "document.addEventListener('keydown',(e)=>{if(e.key==='Escape'&&parent!==window)"
     "parent.postMessage('close-reader','*')});</script>\n</body>", 'iframe Escape hook')

# --- zoom -----------------------------------------------------------------
# The site adds zoom; the app has none. Kept in its own module so a refresh
# re-applies it rather than losing it, and so it can be run against a template
# that already exists. It asserts on every anchor, so if the app's reader moves
# the stage or the footer this stops here instead of shipping a broken reader.
# The filename has a hyphen, so it is loaded by path rather than imported.
_spec = importlib.util.spec_from_file_location(
    'zoom_patch', pathlib.Path(__file__).resolve().parent / 'zoom-patch.py')
zoom_patch = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(zoom_patch)
s = zoom_patch.apply(s)

out.write_text(s, encoding='utf-8')
print(f'{out.relative_to(pathlib.Path.cwd())} written from {src}')
print(f'  {len(s):,} bytes, placeholders: ' +
      ', '.join(sorted(set(re.findall(r'__BBB_\w+__', s)))))
