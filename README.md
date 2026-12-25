# bangbamboom.com — teaser site

A single-page pre-launch site for **Bang Bam Boom**, a comic-creation platform
not yet open. Its one job is collecting a waitlist.

## It is a static site. There is no backend.

One HTML file, a folder of images, deployed to Netlify from this repo. The
waitlist is handled entirely by Clerk's client-side component — no server, no
database, no API, no secret.

If a serverless function ever seems necessary here, something has gone wrong.

## This repo is public

- The Clerk **publishable** key (`pk_...`) lives in `index.html`. That is by
  design — it is meant to sit in page source.
- The Clerk **secret** key (`sk_...`) must never appear here. The teaser does
  not need it and cannot use it.
- No `.env`, no database URL, no storage credential, no model-provider key.

## Layout

| Path | What it is |
|---|---|
| `index.html` | The whole site — markup, styles and the Clerk mount |
| `images/` | Logo derivatives and the five step screenshots |
| `Brand Assets/` | `BangBamBoom Logo with Alpha.png` — the 1254×1254 master |
| `issues/<slug>/` | A comic: `reader.html` and its `pages/` pictures |
| `tools/` | The scripts that build an issue, and the reader template |
| `netlify.toml` | Static publish + security headers. No build command |

Every logo size in `images/` is resampled from the alpha master. Always derive
from it — the flat version without alpha has hard binary edges and looks
stamped-out at small sizes.

## The published issues

`issues/<slug>/reader.html` is the comic reader; `issues/<slug>/pages/` holds
its pictures and `images/cover-<slug>.<hash>.webp` the landing-page thumbnail.

The reader and its ~7MB of pages load **only when a READ button is pressed** —
the iframe has no `src` until then, so the landing page stays around 600KB.

### How a page turn works

The page follows the pointer: drag from a corner or an edge and the page
turns with it, completing if you let go past the spine and falling back if you
let go before it. That is **StPageFlip** (`page-flip` 2.0.7, MIT), the same
library the app uses, and it draws the turning page as one clipped shape, so
no hairline shows at the fold. A hand-built curl did this before, slicing the
page into strips that Safari antialiased separately.

The library is **inlined in the reader**, with its licence notice above it,
and is served from this site. Nothing here loads from a CDN: a reader should
never depend on a third party staying up. The library has had no release since
2021, so treat the copy as ours — if it ever needs a patch, patch the copy and
record it here.

Two things about it that its README does not tell you, both already handled in
`tools/reader-template.html`:

- Its stylesheet, which the bundle injects itself, **misspells `.stf__wrapper`
  as `.sft__wrapper`**, so with `autoSize: false` the wrapper gets no size.
  The template sets `#flipbook .stf__wrapper{position:absolute;inset:0}` to
  make up for it.
- **Single-page view is decided by `minWidth`**, not by the window's shape, so
  the reader sets `minWidth` on every resize to choose the mode itself. Two
  pages are shown unless they would come out much smaller than one page alone
  — a phone held upright — and then it shows one.

### How zoom works

Pinch, double-tap, the wheel, the `+` / `−` buttons in the footer, and the
`+` `-` `0` keys. It tops out at **3x**, in clean 1.5x steps: 100 → 150 → 225
→ 300%. That is **Panzoom** (`@panzoom/panzoom` 4.6.2, MIT), vendored at
`tools/vendor/panzoom-4.6.2.min.js` with its licence and inlined into the
reader, like page-flip and for the same reason.

The hard part is that **StPageFlip reads only `changedTouches[0]`** — it has
no multitouch at all, so a pinch looks to it like a one-finger page-turn drag.
The two libraries are kept apart like this:

- At rest StPageFlip owns the pointer and the reader behaves exactly as it did
  before. Panzoom is bound but `panOnlyWhenZoomed` keeps it quiet, and its
  `handleStartEvent` is overridden to do nothing, because the stock one calls
  `preventDefault` and would swallow the page turn.
- When a second finger lands, the fold already begun by the first is cancelled
  with `pf.userStop(pos, !pf.isUserMove)` and StPageFlip's handlers are
  detached, so Panzoom has the gesture to itself. `ui.setHandlers()` re-reads
  `this.onTouchStart` when it runs, so detaching and reattaching is safe.
- Back at 100% the handlers go on again and turning resumes. Turning while
  zoomed drops to 100% first, so a turn always animates an unscaled book.

On a phone the footer drops the issue title and the percentage readout: a
402px-wide frame cannot hold title, page nav, zoom control and — in the site's
overlay — the Close button that floats over the bar's right-hand end. The page
count says what the title's label did. `body.framed` marks the overlay case,
so the gap left for that Close button is only reserved when it is really there.

Three things worth knowing if you change it:

- **`contain: 'outside'` needs `#pz` to fill the stage, not hug the book.** If
  the box only wraps the letterboxed book, Panzoom scales it up to cover the
  stage and the reader opens at 119% instead of 100%.
- **Safari's WebDriver cannot test a pinch.** It collapses both touch
  pointers into one `mouse` pointer with `pointerId: 1` and fires no
  `touchstart` at all, so Panzoom never sees two pointers. Pinch has to be
  driven with synthetic multi-pointer `PointerEvent`s instead.
- **Zoom does not add resolution.** Every page ships at 1000px wide while the
  source is about 1988px, so past roughly 2x you are magnifying, not revealing.
  The lettering stays readable — that is what zoom is for here — but the
  artwork softens. Shipping a 2x tier would roughly triple the 14 MB of page
  art, so it has not been done.

### Rebuilding an issue

Point the build script at the app's export directory:

    tools/build-issue.sh <export>/publish/release-N <slug> "<title>" "<issue label>"

e.g.

    tools/build-issue.sh ~/Home/layout-lab/exports/issue-cinnamon-and-honey-1/publish/release-23 \
      cinnamon-and-honey "Cinnamon and Honey" "Issue 1"

It resizes every picture (spreads to 2000px, singles to 1000px, so each page
is one height), rebuilds the cover thumbnail, repoints `index.html`, and
renders the reader. 27MB of JPEG becomes about 7MB of WebP at no visible cost
to the lettering.

Which pictures to take, and their labels, come from the **export's own reader
manifest**, not from a directory listing, so the build follows the app when it
moves its files. Release 23 renamed the spread pictures from `pages/` to
`spreads/` and gave `pages/` to the 26 single pages; nothing here needed
changing.

### The scripts

| Script | What it does |
|---|---|
| `tools/build-issue.sh` | the entry point above; the work is in `build-issue.py` |
| `tools/refresh-reader-template.py` | brings the app's reader across into `tools/reader-template.html` |
| `tools/render-reader.py` | fills that template in for one issue |
| `tools/rerender-readers.py` | re-renders on-site readers, pictures untouched |
| `tools/zoom-patch.py` | adds zoom to a reader; run by the refresh, or on its own |
| `tools/test-pairing.py` | checks the page-pairing rule |

**The site owns its reader template.** It is not patched out of each export at
build time any more, because an export is not always there to patch — an issue
outlives the release it came from, and Ken clears old releases off the disk.
`rerender-readers.py` rebuilds a reader from the manifest inside the reader
itself, so every issue can be brought forward without its export.

When the app's reader changes, bring it across and re-render:

    tools/refresh-reader-template.py <export>/reader/index.html
    tools/rerender-readers.py

`refresh-reader-template.py` asserts on every string it rewrites — palette,
titles, manifest, the iframe Escape hook — so if the app's reader has moved on
it fails loudly and names what no longer matches, rather than quietly writing
a half-patched reader. It calls `zoom-patch.py` last, so a refresh keeps zoom
instead of losing it; that patch asserts on its own anchors too.

**The app's reader now inlines its own Bang Bam Boom mark** (a base64 PNG, as
of release 25). The site puts its own mark above the reader panel, so a
refresh needs to strip the app's or the reader will carry two.

### Pairing pages to openings

With `showCover`, the library pairs its pages as `(0)`, `(1,2)`, `(3,4)` … so
**a spread's left half has to land on an odd index**. Where it would not — a
book with no front cover, a lone page mid-book — a blank page goes in first,
or the spread is split across two openings. `render-reader.py` does this, by
the same rule as the app; `tools/test-pairing.py` covers the shapes the site's
own two issues do not reach.

## Going live

1. Create the Clerk **production** instance and swap `CLERK_PUBLISHABLE_KEY` in
   `index.html` from `pk_test_...` to `pk_live_...`. That one line is the only
   change; it also removes Clerk's "Development mode" badge from the panel.
2. Point **bangbamboom.com** at the Netlify site.

The app itself will live at **app.bangbamboom.com** and is hosted separately —
it is not part of this repo.

## Working on it locally

    python3 -m http.server 8123

then open <http://localhost:8123>. There is nothing to build or install.

## Notes for whoever edits this next

- **`colorNeutral` is the one that matters.** Clerk derives muted text, borders
  and dividers from it, not from `colorText`. Left at its black default,
  everything derived renders black-on-black on this ground.
- **Clerk ships its own card** — background, border, shadow, fixed width. The
  `.cl-card` / `.cl-cardBox` rules strip it so it sits *on* the panel rather
  than as a box inside a box.
- **Popovers and modals portal to `<body>`**, outside the container that mounted
  them, so they must be styled with global rules.
- **Appearance variable names moved between Clerk majors.** Both spellings are
  set, and the input is also painted directly in CSS as a backstop.
- **Never give `.step-shot` an explicit `width`.** With a definite width,
  `max-height` clamps the height without recomputing the width, and the
  screenshots render squashed. Both dimensions stay `auto`, bounded by
  `max-width` / `max-height`, so the intrinsic ratio is always preserved.
- **Headless Chrome clamps the viewport to 500px minimum.** A screenshot
  requested narrower renders at 500 and is cropped — that looks exactly like a
  horizontal-overflow bug and is not one.
- **The reader panel is positioned from JS, not centred by flex.** Flex put it
  at `(viewport - panel) / 2`, a half pixel at every odd window width, and the
  frame and everything the reader drew inside it inherited the offset.
  `snapReaderPanel()` sizes and places it on whole **device** pixels. Measure
  with `getBoundingClientRect()`, never by eye: the offset is invisible in a
  screenshot but not to the compositor.
- **The hairline at the fold is gone, and not because of that.** It was chased
  a long way — even pixels, device-pixel snapping, the page-turn geometry —
  and the cause turned out to be the old hand-built curl: it sliced the page
  into strips on a hinged leaf, Safari antialiased each strip on its own
  layer, and perspective drew the leaf fractionally wider than the page
  beneath it. StPageFlip draws the turning page as one clipped shape, so the
  class of bug is gone rather than tuned away. Don't reintroduce a strip-based
  turn.
- **Headless Chrome cannot verify a page turn.** Under
  `--virtual-time-budget` the library's animation never settles — it still
  reads `flipping` seconds later — so every state you sample lags by one
  action and looks like a navigation bug. Drive real Safari with
  `safaridriver --port 4444` over WebDriver instead; a synthetic
  `PointerEvent` cannot start a drag, so use W3C actions for that.
