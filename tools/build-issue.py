#!/usr/bin/env python3
"""Build one on-site issue from a layout-lab export.

    tools/build-issue.py <release-dir> <slug> <display title> <issue label>

e.g. tools/build-issue.py ~/.../publish/release-23 cinnamon-and-honey \
       "Cinnamon and Honey" "Issue 1"

Produces:
    issues/<slug>/pages/NN.<hash>.webp   page pictures, web-sized
    issues/<slug>/reader.html            the reader, from tools/reader-template.html
    images/cover-<slug>.<hash>.webp      the landing-page thumbnail
and repoints index.html at the new cover.

Filenames carry a hash of their contents. Page numbering is reused between
releases while the content behind it changes -- one release turned page 02
from a single page into a spread -- and these files are served immutable for
a year. Without the hash a returning browser keeps the old file and the
reader shows it under the new rules. A new hash means a new URL, so nothing
stale can be reused.

Which pictures to take, and their labels, come from the export's own reader
manifest rather than from a directory listing, so this follows the app when it
moves its files. (Release 23 renamed the spread pictures from pages/ to
spreads/ and gave pages/ to the 26 single pages; reading the manifest meant
that needed no change here.)
"""
import hashlib, json, re, shutil, subprocess, sys, tempfile, pathlib

if len(sys.argv) < 5:
    sys.exit(__doc__)
SRC, SLUG, TITLE, LABEL = (pathlib.Path(sys.argv[1]), *sys.argv[2:5])
ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'tools'))
from importlib.machinery import SourceFileLoader
rr = SourceFileLoader('rr', str(ROOT / 'tools' / 'render-reader.py')).load_module()

reader = SRC / 'reader' / 'index.html'
if not reader.is_file():
    sys.exit(f'no reader/index.html in {SRC}')
src_html = reader.read_text(encoding='utf-8')

m = re.search(r'const P=(\[.*?\]);const ASPECT=([0-9.]+)', src_html, re.S)
if not m:
    sys.exit('could not read the export reader\'s P/ASPECT manifest')
views_in, aspect = json.loads(m.group(1)), float(m.group(2))
fm = re.search(r'const FW=(\d+),FH=(\d+)', src_html)
fw, fh = (int(fm.group(1)), int(fm.group(2))) if fm else (6625, 10188)

print(f'{SLUG}: {len(views_in)} views, aspect {aspect}, page ratio {fw}x{fh}')

# Stale pages must go: a release may have fewer, and old hashed names would
# otherwise linger forever.
pages_dir = ROOT / 'issues' / SLUG / 'pages'
shutil.rmtree(pages_dir, ignore_errors=True)
pages_dir.mkdir(parents=True)

def web_size(path):
    """Spreads are two pages wide, singles one. Halving the target for a
    single keeps every page the same height through the book."""
    w = int(subprocess.run(['sips', '-g', 'pixelWidth', str(path)],
                           capture_output=True, text=True, check=True
                           ).stdout.split()[-1])
    return w, (2000 if w > 2000 else 1000)

def encode(path, target, quality=80):
    tmp = pathlib.Path(tempfile.mkstemp(suffix='.webp')[1])
    subprocess.run(['cwebp', '-quiet', '-q', str(quality),
                    '-resize', str(target), '0', str(path), '-o', str(tmp)], check=True)
    return tmp, hashlib.sha256(tmp.read_bytes()).hexdigest()[:8]

views_out, total = [], 0
for n, v in enumerate(views_in, 1):
    # The manifest's src is relative to the reader, which sits one level down.
    srcfile = (reader.parent / v['src']).resolve()
    if not srcfile.is_file():
        sys.exit(f'view {n} ({v["label"]}): {srcfile} is missing')
    w, target = web_size(srcfile)
    tmp, h = encode(srcfile, target)
    out = f'{n:02d}.{h}.webp'
    shutil.move(str(tmp), pages_dir / out)
    kb = (pages_dir / out).stat().st_size // 1024
    total += kb
    print(f'  {n:02d}  {w}px -> {target}px  {kb}KB  {out}   {v["label"]}')
    views_out.append({'src': f'pages/{out}', 'label': v['label'],
                      'pages': v['pages'], 'kind': v.get('kind', 'standard')})
print(f'  pages total: {total}KB')

# The landing-page thumbnail is always the front cover, hashed for the same
# reason: it changes between releases but index.html names it.
for old in (ROOT / 'images').glob(f'cover-{SLUG}.*.webp'):
    old.unlink()
tmp, ch = encode((reader.parent / views_in[0]['src']).resolve(), 520, quality=82)
cover = f'cover-{SLUG}.{ch}.webp'
shutil.move(str(tmp), ROOT / 'images' / cover)
print(f'  cover: {cover}')

html = rr.render(views_out, TITLE, LABEL, aspect, fw, fh)
(ROOT / 'issues' / SLUG / 'reader.html').write_text(html, encoding='utf-8')
print(f'  issues/{SLUG}/reader.html rebuilt ({len(html):,} bytes)')

# index.html names the cover thumbnail; keep it in step.
idx_path = ROOT / 'index.html'
idx = idx_path.read_text(encoding='utf-8')
pat = re.compile(rf'images/cover-{re.escape(SLUG)}\.[0-9a-f]+\.webp')
if pat.search(idx):
    idx_path.write_text(pat.sub(f'images/{cover}', idx), encoding='utf-8')
    print('  index.html cover reference updated')
else:
    print(f'  NOTE: index.html has no cover-{SLUG} reference yet; add images/{cover}')
print('done.')
