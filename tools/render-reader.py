#!/usr/bin/env python3
"""Fill tools/reader-template.html in for one issue.

    tools/render-reader.py <views.json> <out.html> <title> <label> [aspect]

views.json is the issue's views in reading order:

    [{"src": "pages/01.ab12cd34.webp", "label": "Front cover",
      "pages": 1, "kind": "cover"}, ...]

"pages" is 1 for a lone page and 2 for a two-page spread picture; "kind" is
"cover", "back" or "standard".
"""
import json, re, sys, pathlib

# The library pairs pages as (0), (1,2), (3,4) ... with showCover, so a
# spread's left half has to land on an odd index.  Where it would not, a blank
# goes in first, or the spread is split across two openings.  This is the app's
# rule (layout-lab tests/reader-flip.test.ts), kept in step with it.
def flip_book_pages(views):
    out = []
    def blank(view):
        out.append({'view': view, 'src': None, 'crop': '', 'hard': False})
    for k, v in enumerate(views):
        if v['pages'] > 1:
            if len(out) % 2 == 0:
                blank(k)
            out.append({'view': k, 'src': v['src'], 'crop': 'l', 'hard': False})
            out.append({'view': k, 'src': v['src'], 'crop': 'r', 'hard': False})
            continue
        # A lone page: the back cover, or the last page, sits on the left;
        # any other on the right.
        on_left = v.get('kind') == 'back' or (k == len(views) - 1 and k > 0)
        if (len(out) % 2 == 0) if on_left else (len(out) % 2 == 1):
            blank(k)
        out.append({'view': k, 'src': v['src'], 'crop': '', 'hard': False})
    if out:
        out[0]['hard'] = True          # the covers are stiff
    last = len(out) - 1
    if last > 0 and last % 2 == 1:
        out[last]['hard'] = True
    return out


def render(views, title, label, aspect, fw=6625, fh=10188):
    tpl = (pathlib.Path(__file__).resolve().parent / 'reader-template.html')
    s = tpl.read_text(encoding='utf-8')
    j = lambda o: json.dumps(o, ensure_ascii=False, separators=(',', ':'))
    for key, val in [
        ('__BBB_P__', j(views)),
        ('__BBB_FL__', j(flip_book_pages(views))),
        ('__BBB_ASPECT__', repr(round(aspect, 5))),
        ('__BBB_FW__', str(fw)), ('__BBB_FH__', str(fh)),
        ('__BBB_TITLE__', title), ('__BBB_LABEL__', label),
    ]:
        assert key in s, f'template has no {key}; refresh it'
        s = s.replace(key, val)
    left = re.findall(r'__BBB_\w+__', s)
    assert not left, f'unfilled placeholders: {sorted(set(left))}'
    return s


if __name__ == '__main__':
    if len(sys.argv) < 5:
        sys.exit(__doc__)
    views = json.load(open(sys.argv[1], encoding='utf-8'))
    aspect = float(sys.argv[5]) if len(sys.argv) > 5 else 0.65031
    html = render(views, sys.argv[3], sys.argv[4], aspect)
    out = pathlib.Path(sys.argv[2])
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(html, encoding='utf-8')
    print(f'  {out} rendered ({len(views)} views, {len(html):,} bytes)')
