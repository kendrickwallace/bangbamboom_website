#!/usr/bin/env bash
# Build one on-site issue from a layout-lab export.
#
#   tools/build-issue.sh <release-dir> <slug> <display title> <issue label>
#
# e.g. tools/build-issue.sh ~/.../publish/release-8 cinnamon-and-honey \
#        "Cinnamon and Honey" "Issue 1"
#
# Produces:
#   issues/<slug>/pages/NN.<hash>.webp   page images, web-sized
#   issues/<slug>/reader.html            the exported reader, adapted
#   images/cover-<slug>.<hash>.webp      the landing-page thumbnail
# and repoints index.html at the new cover.
#
# Filenames carry a hash of their contents. Page numbering is reused between
# releases while the content behind it changes — one release turned page 02
# from a single page into a spread — and these files are served immutable for
# a year. Without the hash a returning browser keeps the old file and the
# reader slices it under the new rules. A new hash means a new URL, so nothing
# stale can be reused.
set -euo pipefail

SRC="${1:?usage: build-issue.sh <release-dir> <slug> <title> <issue-label>}"
SLUG="${2:?missing slug, e.g. cinnamon-and-honey}"
TITLE="${3:?missing display title}"
LABEL="${4:?missing issue label, e.g. \"Issue 1\"}"

[ -d "$SRC/pages" ] || { echo "no pages/ in $SRC" >&2; exit 1; }
[ -f "$SRC/reader/index.html" ] || { echo "no reader/index.html in $SRC" >&2; exit 1; }
cd "$(dirname "$0")/.."

# Stale pages must go: a release may have fewer, and old hashed names would
# otherwise linger forever.
rm -rf "issues/$SLUG/pages"
mkdir -p "issues/$SLUG/pages"
MAP=$(mktemp); echo '{' > "$MAP"

total=0
for f in "$SRC"/pages/*.jpg; do
  n=$(basename "$f" .jpg)
  w=$(sips -g pixelWidth "$f" | awk '/pixelWidth/{print $2}')
  # Spreads are two pages wide, singles one. Halving the target for singles
  # keeps every page the same height through the book.
  if [ "$w" -gt 2000 ]; then target=2000; else target=1000; fi
  tmp=$(mktemp -t page).webp
  cwebp -quiet -q 80 -resize "$target" 0 "$f" -o "$tmp"
  h=$(shasum -a 256 "$tmp" | cut -c1-8)
  out="$n.$h.webp"
  mv "$tmp" "issues/$SLUG/pages/$out"
  echo "  \"$n\": \"$out\"," >> "$MAP"
  kb=$(( $(stat -f%z "issues/$SLUG/pages/$out") / 1024 ))
  total=$(( total + kb ))
  printf '  %s  %spx -> %spx  %sKB  %s\n' "$n" "$w" "$target" "$kb" "$out"
done
echo '  "_":""}' >> "$MAP"
echo "  pages total: ${total}KB"

# The landing-page thumbnail is always the front cover, hashed for the same
# reason: it changes between releases but index.html names it.
rm -f "images/cover-$SLUG."*.webp
tmpc=$(mktemp -t cover).webp
cwebp -quiet -q 82 -resize 520 0 "$SRC/pages/01.jpg" -o "$tmpc"
ch=$(shasum -a 256 "$tmpc" | cut -c1-8)
mv "$tmpc" "images/cover-$SLUG.$ch.webp"
echo "  cover: cover-$SLUG.$ch.webp"

python3 - "$SRC/reader/index.html" "$MAP" "cover-$SLUG.$ch.webp" "$SLUG" "$TITLE" "$LABEL" <<'PY'
import sys, json, re
src, mapfile, cover, slug, title, label = sys.argv[1:7]
s = open(src, encoding='utf-8').read()
pagemap = json.load(open(mapfile))

# Point each manifest entry at its hashed WebP beside this file.
for n, out in pagemap.items():
    if n == '_':
        continue
    old = f'"../pages/{n}.jpg"'
    assert old in s, f'reader manifest has no entry for page {n}'
    s = s.replace(old, f'"pages/{out}"')
assert '../pages/' not in s, 'a page reference was left unhashed'

# Repaint in the site palette.
for old, new in [
    ('background:#0d0d0f;color:#ddd', 'background:#14110E;color:#EFE9E0'),
    ('#flip .cover.bare{background:#0d0d0f}', '#flip .cover.bare{background:#14110E}'),
    ('background:#141417;border-top:1px solid #222', 'background:#1C1814;border-top:2px solid #322B22'),
    ('color:#999;font-size:13px', 'color:#A99E90;font-size:13px'),
    ('footer b{color:#eee}', 'footer b{color:#EFE9E0}'),
    ('border:1px solid #333;border-radius:6px;background:#222;color:#eee',
     'border:1px solid #322B22;border-radius:0;background:#241F19;color:#EFE9E0'),
    ('.turn:hover{background:#333}',
     '.turn:hover{background:#F07020;color:#14110E;border-color:#F07020}'),
]:
    assert old in s, f'reader template changed; no match for: {old[:48]}'
    s = s.replace(old, new)

# Public title instead of the internal slug and release number.
s = re.sub(r'<title>.*?</title>', f'<title>{title} — {label}</title>', s, count=1)
s, n = re.subn(r'<b>[^<]*</b><span>Release \d+</span>',
               f'<b>{title}</b><span>{label}</span>', s, count=1)
assert n == 1, 'reader footer markup changed; title/release line not found'

# Running in an iframe: let Escape close the overlay.
anchor = "addEventListener('resize',layout);"
assert anchor in s, 'reader script changed; resize hook not found'
s = s.replace(anchor,
  "document.addEventListener('keydown',(e)=>{if(e.key==='Escape'&&parent!==window)"
  "parent.postMessage('close-reader','*')});\n" + anchor)

open(f'issues/{slug}/reader.html', 'w', encoding='utf-8').write(s)
print(f'  issues/{slug}/reader.html rebuilt')

# index.html names the cover thumbnail; keep it in step.
idx = open('index.html', encoding='utf-8').read()
pat = re.compile(rf'images/cover-{re.escape(slug)}\.[0-9a-f]+\.webp')
if pat.search(idx):
    open('index.html', 'w', encoding='utf-8').write(pat.sub(f'images/{cover}', idx))
    print('  index.html cover reference updated')
else:
    print(f'  NOTE: index.html has no cover-{slug} reference yet; add images/{cover}')
PY
echo "done."
