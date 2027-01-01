#!/usr/bin/env python3
"""Build cooks-lagoon/index.html from the approved design in Designs/.

The design package (Designs/cooks-lagoon/, gitignored — it is source material,
not site content) is the visual source of truth, per its own brief. This script
is the only thing that turns it into the page the site serves, so a new design
drop is re-applied by re-running it rather than hand-edited into place.

What it does, in order:

  1. Encodes the 13 design assets to WebP and gives each a content hash, then
     rewrites the page's src attributes to point at them. The hash is what
     makes the filenames safe under netlify.toml's `immutable` rule for
     /images/*: a changed image gets a new name, so a returning visitor is
     never served last month's artwork for a year.
  2. Swaps Google Fonts for the two self-hosted families. The rest of the site
     makes no request to anyone but itself and its tests assert that; this page
     is not going to be the exception.
  3. Wires every href="#" placeholder the brief lists, and fills the [YEAR]
     the design left for Ken.
  4. Adds the comic reader as an overlay on this page, in its own palette.
  5. Adds lazy loading below the fold, and the sharing metadata a page meant
     for promotion needs.

Every edit asserts on its anchor, so if the design moves out from under it this
stops here instead of shipping a broken page.

Usage:  python3 tools/build-cooks-lagoon.py
"""

import hashlib
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
DESIGN = ROOT / 'Designs' / 'cooks-lagoon'
OUT_DIR = ROOT / 'cooks-lagoon'
IMG_DIR = ROOT / 'images' / 'cooks-lagoon'

# Kindle store listing. Only Issue 1 is on Kindle. Ken sent a second link on
# 25 December 2026 which turned out to be the Victoria Clarke book, not
# Cinnamon & Honey Issue 2 — kept out of here deliberately so nobody wires it
# back in by mistake. Issue 2 is a January 2027 release and is for sale
# nowhere yet, so it gets a date instead of a button.
KINDLE = {
    1: 'https://a.co/d/03DE0g9q',
    # Issue 2 went on sale 1 January 2027. Ken confirmed it live that day;
    # the short link resolves to ASIN B0HTX7T67W.
    2: 'https://a.co/d/0ezArR3O',
}
# ISSUE_2_STATUS held 'Coming in January 2027' and is gone with the status
# line it filled: the issue is out, so the card carries buttons like Issue
# 1's instead. The kicker above the title still reads 'Issue #2 - January
# 2027', which was a promise and is now a publication date.

# Issue 1's first review, published 31 December 2026 by University of Meta
# Studies and shown at the foot of the issues section.
#
# The quote is the craft paragraph rather than the livelier lines around it.
# The reviewer opens on "TnA" and calls the book a fun, sexy "adult dramedy",
# which is fair and is not the point. The card that sells this issue on the
# front page carries a TEEN 13+ badge, and a pull quote about the cheesecake
# sitting beside that badge argues with itself. This passage instead says the
# writing is the best part, which is the stronger claim and the one the rest
# of the site is already making.
#
# REALLY is the reviewer's own emphasis, kept as they set it. The quote is
# their words unaltered; nothing is trimmed inside it, so there is no ellipsis
# doing quiet work.
REVIEW = {
    'url': 'https://universityofmetastudies.com/cinnamon-honey-peles-kiss'
           '-a-22-page-island-romp-with-real-storytelling/',
    'outlet': 'University of Meta Studies',
    'author': 'KL',
    'score': '5 / 5',
    'quote': 'The story, although only 22 pages long, is REALLY well '
             'crafted. The characters are actually very well fleshed out in '
             'very few words.',
}


# The issues with a reader on the site. Issue 2 joined on 1 January 2027,
# built by tools/build-issue.py from layout-lab release-11 -- the same build
# as the PDF Ken published to Amazon, checked by hashing the two files rather
# than by trusting the dates on them.
READER_SRC = {
    1: '../issues/cinnamon-and-honey/reader.html',
    2: '../issues/cinnamon-and-honey-2/reader.html',
}
# The apostrophe is a typographic one (&rsquo;), and that is load-bearing, not
# just good manners. Netlify's asset post-processing rewrites every <a> whose
# href points at a .html page, to serve it at an extensionless "pretty" URL,
# and re-serialises the whole tag in single quotes as it goes. Given a plain
# ASCII ' in a neighbouring attribute it emits a backslash escape, which HTML
# does not have: the browser ends the value at the backslash and reads the
# rest as junk attributes. These links are the only <a> tags on the page
# pointing at a .html file, so they are the only ones exposed. Issue 1's
# label wants an apostrophe, and a &rsquo; gives Netlify nothing to escape.
# Issue 2's title has none to begin with, but it is written to the same rule
# on purpose: the rule is about labels, not about which title happens to need
# it today. The guard in step 11 keeps both honest.
READER_LABEL = {
    1: 'Cinnamon and Honey, Issue 1: Pele&rsquo;s Kiss',
    2: 'Cinnamon and Honey, Issue 2: Curse of the Stolen Idol',
}

# ---------------------------------------------------------------------------
# Copy the site says that the design file does not.
#
# These live here rather than in Designs/cooks-lagoon/index.html because that
# file is a design-tool export: re-exporting it would quietly undo any edit
# made there, and the undoing would look exactly like a normal design update.
# Applied here they survive a re-export, and because each one asserts on its
# old text, a drop that no longer contains it stops the build instead of
# shipping the stale line.
#
# This is the whole list. If you want to know where the live page differs in
# wording from the approved design, it is here and nowhere else.
# ---------------------------------------------------------------------------

# Assets the design package ships smaller than the page now needs. The brief
# lists where each one came from; these are those originals. Each is optional
# — if the path is not there, the build falls back to the design's own copy
# and says so, so this never becomes a reason the page cannot be rebuilt.
_COMIC = pathlib.Path.home() / 'Home' / 'Cinnamon and Honey Comic'
HIGHER_RES = {
    'interior.jpg': _COMIC / "Cook's Lagoon Bar Design" / "Cook' Lagoon Beach Bar Interior.png",
    # The design package ships this flattened to a trimmed JPEG. The original
    # is a transparent PNG with the paper's torn edges intact, which is what
    # lets it sit beside the Stolen Idol card as a matching pair.
    'recipe.jpg': _COMIC / 'Graphics Elements' / "Pele's Kiss Recipe Card.png",
}

# The whole cast, re-drawn by Ken at 5:7 and delivered in one folder on
# 26 December 2026.
#
# These are NOT cropped, and that is a decision rather than an oversight. The
# brief says the cast portraits are head-and-shoulders crops and rules out
# pin-up framing; Ken's 5:7 art is framed looser than that. Both versions were
# rendered side by side and put to him on 26 December 2026, and he chose to
# show the art whole, so the brief's rule is superseded for the cast. Do not
# "restore" a crop here without asking him first.
#
# Every card on the page was reshaped to 5:7 to match (see step 6), so cover
# has almost nothing to trim: the only loss is about 1.3% of the width on
# Cinnamon and Honey, whose 4px border leaves a picture box a shade squarer
# than 5:7. Full height is shown everywhere.
#
# The width is per portrait because the cards are not the same size. Each is
# roughly 3x the widest the card is ever drawn — measured in Safari across
# 1440, 1180, 900 and 390px — which is as much as any current screen asks
# for. The 1500px originals would be several times the bytes for nothing.
PORTRAIT_DIR = ROOT / 'images' / 'Website Character Portraits'
PORTRAITS = {
    # design asset  ->  (file in PORTRAIT_DIR, encoded width)
    'cinnamon.jpg': ('Cinnamon Web Portrait.png',       '540'),   # card 172px
    'honey.jpg':    ('Honey Web Portrait.png',          '540'),
    'walt.jpg':     ('Walt Web Portrait.png',           '840'),   # card up to 278px
    'marcus.jpg':   ('Marcus Web Portrait.png',         '840'),
    'teva.jpg':     ('Teva Web Portrait.png',           '840'),
}

# The two cats share one picture now, so their separate design assets are not
# encoded at all. Ken drew them as a pair on 26 December 2026 after the
# alternative — two half-width slices of the single portraits — turned out to
# show only 48% of each cat and cut both tails off. Skipping them here is what
# keeps a pair of unreferenced WebPs out of images/cooks-lagoon/.
SKIP_ASSETS = {'tiger.jpg', 'cyclone.jpg'}

# Images the page uses that the design package does not contain. Ken supplied
# the Stolen Idol card on 25 December 2026, after the design was approved.
EXTRA_ASSETS = {
    'idol': (ROOT / 'images' / 'Stolen Idol Drink Recipe.png', None),
    # Both cats in one 5:7 portrait. Sized like the regulars it sits beside,
    # not like the recipe cards, which is why these carry their own width now.
    'cats': (PORTRAIT_DIR / 'Combined Cats Web Portrait.png', '840'),
    # Ken's key art for the comic, delivered 26 December 2026. Shown in a
    # 380px rail (see step 5b), so 800 covers a 2x screen with a little room.
    # Encoded whole: the white margin is part of the picture here, not padding
    # to be cropped. See the mount note in step 5b.
    'poster': (ROOT / 'images' / 'Cinnamon and Honey Poster.png', '800'),
}

# The share card: the picture Messages, Facebook, Slack and the rest draw when
# someone pastes a link to this page. Until 27 December 2026 this pointed at
# Issue 1's cover, which is 720x1114 portrait where every major platform builds
# its preview tile at 1200x630, so it arrived cropped or pillarboxed; and it was
# a WebP, which Facebook takes but link preview clients are uneven about.
#
# This one is Ken's Paradise Air boarding pass, drawn 27 December 2026 -- the
# same ticket that links here from the front page, so the card and the link
# are the same object. It carries the orange brand bar his Bang Bam Boom card
# carries, and the two read as a set.
#
# Saved as a JPEG at q95, 241K against 808K as a PNG. The artwork is printed
# paper with grain all through it, which hides JPEG ringing: compared at 2x on
# the hard cream-on-green type edges, the two are indistinguishable.
#
# Made by hand rather than in this script on purpose. Flattening and
# re-encoding would mean a real image library, where the only thing this build
# needs is cwebp, and a share card changes about as often as the logo does.
# The name carries a content hash like everything else under images/, so a new
# card arrives at a new address and no cache has to expire: to replace it,
# drop the file in and change this one line.
SHARE_CARD = 'images/share-cooks-lagoon.a4045344.jpg'

# The recipe cards are shown at up to 480 CSS px, so 1000 covers a 2x screen.
CARD_WIDTH = '1000'

# Ken supplied 1958 as the year Dado opened the bar, on 25 December 2026. It is
# not on the page any more: the timeline that carried it was removed the same
# day. Kept here so the fact is not lost if it ever wants a home in the prose.
OPENED_UNUSED = '1958'

# Hero standfirst, revised by Ken on 25 December 2026. The design's original
# line gave away that the box gets opened; this one sells the bar instead.
HERO_OLD = ('A thatch-roofed beach bar with sand for a floor, a locked recipe box '
            'on the back bar, and two bartenders who keep finding out why it was '
            'locked. Home of the comic ')
HERO_NEW = ('A thatch-roofed beach bar with stunning views, a secret recipe box on '
            'the back bar, and two bartenders who keep it all running. Home of the '
            'comic ')

# Hero eyebrow, revised by Ken on 25 December 2026: the bar keeps the region
# but stops naming a real island. The CSS uppercases it, so this reads
# PARADISE · FRENCH POLYNESIA on the page. The separator is the design's own
# middle dot, which is what the issue kickers below use too — a hyphen between
# the two would read as a compound word rather than a separator.
EYEBROW_OLD = 'Mo&rsquo;orea &middot; French Polynesia'
EYEBROW_NEW = 'Paradise &middot; French Polynesia'

# The story-of-the-bar paragraph, rewritten by Ken on 25 December 2026. Two
# mechanical changes to what he sent, both flagged to him: the "--" is set as
# a real em dash entity, matching how the design writes every other special
# character, and a stray comma in "a Filipino bartender named, Dado, who" is
# dropped, since it left the sentence ungrammatical.
STORY_OLD = ('Cook&rsquo;s Lagoon was founded by Dado, a Filipino bartender who named his '
             'bar for Captain Cook and kept his best recipes under a padlock. He is gone '
             'now. The bar, the box and everything in it belong to the two women who '
             'worked for him.')
STORY_NEW = ('Cook&rsquo;s Lagoon was founded by a Filipino bartender named Dado, who named '
             'his bar for Captain Cook. He kept his best recipes locked away, and his '
             'secret mixes were never revealed. When Dado passed he left the bar, the '
             'recipes and the view to the lagoon to the only family he had&mdash;the two '
             'women who worked for him.')

# The story section's heading, rewritten by Ken on 25 December 2026. The
# original named the box, which his rewritten paragraph beneath it no longer
# does — and the timeline entry that did was removed the same day. This one
# agrees with the copy under it.
HEADING_OLD = 'Dado built it. Dado locked the box.'
HEADING_NEW = 'The bar that Dado built.'

# The house-rule paragraph, rewritten by Ken on 25 December 2026. The design's
# original answered its own question; this one leaves it open.
RULE_OLD = ('Every strange thing that happens at Cook&rsquo;s Lagoon has an ordinary '
            'explanation: weather, cats, bad dates, strong drinks. No spells, no talking '
            'creatures. You decide.')
RULE_NEW = ('Strange things seem to happen at Cook&rsquo;s Lagoon. Is there some mystical '
            'force at work, or is it just coincidence? Or is it just the rum?')

# ---------------------------------------------------------------------------
# The cast descriptions, rewritten by Ken on 26 December 2026.
#
# Cinnamon's and Honey's were two paragraphs each and are now one, so the
# second <p> of each is deleted rather than left behind empty. Ken's text had
# "somepone" for "someone" in Marcus's line, and straight apostrophes
# throughout; both are corrected here, the apostrophes to the &rsquo; the rest
# of the page uses.
#
# Walt loses the only year left on the page: with the timeline gone, "Dado's
# barback back in 1961" was the last date in the prose.
# ---------------------------------------------------------------------------

CINNAMON_OLD = ('She runs the bar and has seen it all: cynical, sarcastic and completely '
                'sure of herself. She would never admit how much she likes Honey&rsquo;s '
                'sunshine.')
CINNAMON_NEW = ('She runs the bar and has seen it all: cynical, sarcastic and completely '
                'sure of herself. She would never admit how much she likes Honey&rsquo;s '
                'free spirit. She keeps Dado&rsquo;s spirit alive.')
CINNAMON_DROP = ('\n<p style="margin: 0">Keeper of Dado&rsquo;s recipe box, and the only '
                 'one who knows where the candles are.</p>')

HONEY_OLD = ('Still learning the trade. Spontaneous, perky and impossible to discourage. '
             'There is always a shaker, a tray or a bar towel in her hands.')
HONEY_NEW = ('Still learning the trade. Spontaneous, perky and impossible to discourage. '
             'She wears her plumeria on the side that says she is taken. She has no idea, '
             'and wonders why nobody asks her out.')
HONEY_DROP = ('\n<p style="margin: 0">She wears her plumeria on the side that says she is '
              'taken. She has no idea, and wonders why nobody asks her out.</p>')

WALT_OLD = ('Dado&rsquo;s barback back in 1961. Still on the corner stool, still '
            'remembering everything, still not telling.')
WALT_NEW = ('Walt has been a regular at Cook&rsquo;s since it opened. Still on the corner '
            'stool, he remembers almost everything. What he doesn&rsquo;t remember, he '
            'makes up.')

MARCUS_OLD = ('Bookish, handsome and oblivious. Arrives with a paperback. Honey&rsquo;s '
              'crush, right up until his boyfriend walks in.')
MARCUS_NEW = ('Bookish, handsome and oblivious. He&rsquo;s Honey&rsquo;s type, but someone '
              'else seems to have caught his eye.')

TEVA_OLD = ('Marcus&rsquo;s Tahitian partner. Always knows exactly what Marcus is going '
            'to order.')
TEVA_NEW = ('A local surfer who hangs out at Cook&rsquo;s for a cool drink after hitting '
            'the reef break.')

CATS_OLD = 'The bar cats. They rule the rum shelves and have opinions about every customer.'
CATS_NEW = ('The bar cats. They moved in one day and no one had the heart to kick them '
            'out. They have opinions.')

# Teva's role label. His description no longer says he is Marcus's partner,
# and Marcus's new line only hints that someone has caught his eye — a card
# headed "The boyfriend" directly beside it answers that hint before the
# reader has a chance to wonder. Ken chose "The surfer" on 26 December 2026.
TEVA_LABEL_OLD = '>The boyfriend<'
TEVA_LABEL_NEW = '>The surfer<'

# The interior photograph's caption, rewritten by Ken on 25 December 2026. The
# design's original described the furniture; this one invites the reader in.
# Ken's text read "no mater" and a straight apostrophe in "It's" — the typo is
# corrected here and the apostrophe set as &rsquo;, which is what the rest of
# the page's prose uses.
CAPTION_OLD = ('The long bar. The glass floats and the pufferfish lamp change color '
               'whenever they feel like it.')
CAPTION_NEW = ('Pull up a spot at the bar, have Cinnamon mix up a strong cocktail for '
               'you, and enjoy the view. It&rsquo;s stunning no matter which way you look.')


# The cast section's heading, broadened by Ken on 26 December 2026. "Stool" was
# Walt's joke and only Walt's: his description still puts him on the corner
# stool, and nobody else in the cast sits at the bar at all. "Place in the bar"
# covers the whole room the portraits actually show.
STOOL_OLD = 'Everybody has a favorite stool.'
STOOL_NEW = 'Everybody has a favorite place in the bar.'


RAIL_CSS = """
/* The poster rail in the Cinnamon & Honey section.
   The poster is placed in the cards' grid row only, not spanning the heading
   row as well, so align-self:center centres it on the two character cards
   rather than on the cards plus the heading. Ken asked for it level with the
   cards on 26 December 2026; centring on the whole column would leave it
   about 64px high of that.
   Side by side only from 1020px up, and that number is measured rather than
   round: the rail is 380px, the gap 44px, and each card needs about 500px
   before its portrait and text stop sitting side by side, which with the
   section's 32px padding puts the floor just under 1020. It also matches the
   width at which the nav goes sticky, so the page changes shape once, not
   twice. Below it everything stacks in DOM order: poster, heading, cards. */
.cl-rail{display:flex;flex-direction:column;gap:32px}
/* Stacked, the poster would otherwise stretch to the full column width: 955px
   measured at a 1019px viewport, well past the 800px it is encoded at, and
   bigger than anything else on the page. Held to the same 380px it gets beside
   the cards, so it is one size at every width and 2x stays inside the encode.
   align-self does double duty here: it centres across the flex column's cross
   axis (horizontally) when stacked, and down the grid row (vertically) when
   side by side. */
.cl-rail-poster{align-self:center;width:100%;max-width:380px}
@media (min-width: 1020px){
  .cl-rail{display:grid;grid-template-columns:380px minmax(0,1fr);
           column-gap:44px;row-gap:32px;align-items:start}
  .cl-rail-poster{grid-column:1;grid-row:2;align-self:center;max-width:none}
  .cl-rail-head{grid-column:2;grid-row:1}
  .cl-rail-cards{grid-column:2;grid-row:2}
}
"""

STICKY_CSS = """
/* The nav holds its place while the page scrolls under it.
   Only from 1020px up, and that ceiling is the whole design problem rather
   than a round number: the bar holds six links on one 58px row down to
   1020px, wraps to two rows (108px) below that, and by phone widths is four
   rows and 208px — 26% of a 390px phone, parked over the artwork for the
   entire scroll. A bar that costs a quarter of the screen is worse than one
   that scrolls away, so below 1020px it still scrolls away.
   z-index stays under the reader overlay's 100. It does not need to compete:
   body.cl-reading hides .cl-page, nav included, while the reader is open. */
@media (min-width: 1020px){
  .nav{position:sticky;top:0;z-index:50}
  /* So the five section links land below the bar instead of behind it. One
     rule on the scroller covers all of them, where scroll-margin would need
     one per target, and this also applies when the browser restores a
     position on reload. 58px is the bar's measured one-row height: it is
     padding 6px twice plus a 46px link box. If the design changes either,
     this number changes with it. */
  html{scroll-padding-top:58px}
}
"""


def fail(msg):
    sys.exit(f'build-cooks-lagoon: {msg}')


def png_size(path):
    """Width and height from a PNG's IHDR header.

    Read by hand rather than with a decoder: this script's only dependency is
    cwebp, and a portrait crop is not worth making it need an image library too.
    """
    head = path.read_bytes()[:24]
    if head[:8] != b'\x89PNG\r\n\x1a\n' or head[12:16] != b'IHDR':
        fail(f'{path.name} is not a PNG, so its size cannot be read for cropping')
    return int.from_bytes(head[16:20], 'big'), int.from_bytes(head[20:24], 'big')


def sub1(s, old, new, what):
    """Replace exactly one occurrence, or stop."""
    n = s.count(old)
    if n != 1:
        fail(f'expected 1 "{what}", found {n}')
    return s.replace(old, new)


# ---------------------------------------------------------------- images ----

def build_images():
    """Encode every design asset to WebP under a content-hashed name."""
    if not DESIGN.exists():
        fail(f'design package not found at {DESIGN}')
    IMG_DIR.mkdir(parents=True, exist_ok=True)
    for stale in IMG_DIR.glob('*.webp'):
        stale.unlink()

    mapping, total = {}, 0
    for f in sorted((DESIGN / 'assets').iterdir()):
        if f.suffix.lower() not in ('.jpg', '.jpeg', '.png') or f.name in SKIP_ASSETS:
            continue
        # -q 80 is the site's encoder setting everywhere else; keep it here so
        # every image on the site is made the same way.
        source = HIGHER_RES.get(f.name, f)
        if not source.exists():
            print(f'  note: {source.name} not found, using the design copy of {f.name}')
            source = f
        size = ['-resize', CARD_WIDTH, '0'] if f.name == 'recipe.jpg' else []

        # See PORTRAITS: shown whole, only scaled down.
        if f.name in PORTRAITS:
            fname, width = PORTRAITS[f.name]
            portrait = PORTRAIT_DIR / fname
            if not portrait.exists():
                fail(f'portrait source not found: {portrait}')
            pw, ph = png_size(portrait)
            # The cards are 5:7 now, so art that is not stops the build rather
            # than being silently cropped to fit.
            if abs(pw / ph - 5 / 7) > 0.01:
                fail(f'{portrait.name} is {pw}x{ph}, ratio {pw/ph:.3f}; the cards '
                     f'are 5:7 ({5/7:.3f}). Re-export it or reshape the card.')
            source = portrait
            size = ['-resize', width, '0']
            print(f'  {f.stem}: {pw}x{ph} (5:7) -> {width}px wide, uncropped')

        out = subprocess.run(['cwebp', '-quiet', '-q', '80', *size, str(source), '-o', '-'],
                             capture_output=True)
        if out.returncode != 0:
            fail(f'cwebp failed on {f.name}: {out.stderr.decode()[:200]}')
        data = out.stdout
        total += len(data)
        name = f'{f.stem}.{hashlib.sha256(data).hexdigest()[:8]}.webp'
        (IMG_DIR / name).write_bytes(data)
        mapping[f'assets/{f.name}'] = f'../images/cooks-lagoon/{name}'

    for key, (src, width) in EXTRA_ASSETS.items():
        if not src.exists():
            fail(f'extra asset {key} not found at {src}')
        out = subprocess.run(['cwebp', '-quiet', '-q', '80',
                              '-resize', width or CARD_WIDTH, '0',
                              str(src), '-o', '-'], capture_output=True)
        if out.returncode != 0:
            fail(f'cwebp failed on {src.name}: {out.stderr.decode()[:200]}')
        data = out.stdout
        total += len(data)
        name = f'{key}.{hashlib.sha256(data).hexdigest()[:8]}.webp'
        (IMG_DIR / name).write_bytes(data)
        mapping[f'extra:{key}'] = f'../images/cooks-lagoon/{name}'
    return mapping, total


# ------------------------------------------------------------------ fonts ----

FONT_CSS = """
/* Kaushan Script and Josefin Sans, served by this site rather than by Google.
   The rest of bangbamboom.com makes no request to any third party and its
   tests check for exactly that; a page that phoned out for its fonts would be
   the first crack in it, would hand every visitor's IP address to Google, and
   would silently lose its whole look anywhere Google is slow or blocked.
   Both families are SIL Open Font License 1.1 — see fonts/OFL-*.txt, carried
   alongside them the way the reader carries Panzoom's MIT text.

   Josefin Sans is one variable file covering the whole weight axis, so it is
   declared once as a range rather than three times at 400, 600 and 700. */
@font-face{
  font-family:'Josefin Sans';font-style:normal;font-weight:100 700;
  font-display:swap;src:url(fonts/josefin-sans-latin.woff2) format('woff2');
}
@font-face{
  font-family:'Kaushan Script';font-style:normal;font-weight:400;
  font-display:swap;src:url(fonts/kaushan-script-latin.woff2) format('woff2');
}
"""

# ---------------------------------------------------------------- reader ----

READER_CSS = """
/* The comic reader, as an overlay on this page rather than a trip to the dark
   main site. Same behaviour as the reader on the home page — whole-pixel
   panel, Escape, click-outside, focus returned — but dressed in the bar's own
   colours, because the brief says this page keeps its daytime look. */
.cl-reader{
  position:fixed;inset:0;z-index:100;
  background:rgba(11,8,6,.82);
  backdrop-filter:blur(5px);-webkit-backdrop-filter:blur(5px);
  display:flex;align-items:center;justify-content:center;padding:40px;
}
.cl-reader[hidden]{display:none}
.cl-reader-panel{
  position:relative;display:flex;flex-direction:column;overflow:hidden;
  width:min(1180px,100%);height:min(920px,100%);
  background:#0B0806;border:2px solid #12423F;border-radius:6px;
  box-shadow:0 24px 70px rgba(0,0,0,.65);
}
.cl-reader iframe{flex:1;width:100%;border:0;display:block}
/* Sits in the reader's own footer bar, whose right-hand column it leaves
   clear — the reader adds body.framed when it is in a frame for just this. */
.cl-reader-close{
  position:absolute;bottom:6px;right:12px;z-index:2;
  height:32px;padding:0 14px;border:1px solid #1F6F6B;border-radius:999px;
  background:#12423F;color:#FFF8E7;
  font:700 12px 'Josefin Sans',system-ui,sans-serif;letter-spacing:.06em;
  text-transform:uppercase;cursor:pointer;
}
.cl-reader-close:hover{background:#E9B43A;color:#2B1A10;border-color:#E9B43A}
/* The backdrop is not fully opaque, so the page would otherwise show through
   it as a smear. Hide the page itself while reading; visibility, not display,
   so nothing reflows and the scroll position survives. */
body.cl-reading .cl-page{visibility:hidden}
"""

READER_HTML = """
<div class="cl-reader" id="cl-reader" hidden role="dialog" aria-modal="true" aria-label="Comic reader">
  <div class="cl-reader-panel" id="cl-reader-panel">
    <button class="cl-reader-close" id="cl-reader-close" type="button">Close &#10005;</button>
    <iframe id="cl-reader-frame" title="Comic reader" allowfullscreen></iframe>
  </div>
</div>
"""

READER_JS = """
<script>
(function(){
  var reader = document.getElementById('cl-reader');
  var panel  = document.getElementById('cl-reader-panel');
  var frame  = document.getElementById('cl-reader-frame');
  var close  = document.getElementById('cl-reader-close');
  var lastFocus = null;

  /* Whole device pixels. A panel on a half pixel makes the flip reader show a
     hairline seam down the gutter mid-turn, which is what this avoids. */
  function snap(){
    if (reader.hidden) return;
    var dpr = window.devicePixelRatio || 1;
    var px = function(v){ return Math.round(v * dpr) / dpr; };
    var pad = parseFloat(getComputedStyle(reader).paddingLeft) || 0;
    var vw = window.innerWidth, vh = window.innerHeight;
    var w = Math.min(1180, vw - 2 * pad);
    var h = Math.min(920,  vh - 2 * pad);
    /* Even, so the interior inside the 2px borders is even too. */
    w = Math.max(2, Math.floor(w / 2) * 2);
    h = Math.max(2, Math.floor(h / 2) * 2);
    panel.style.position = 'absolute';
    panel.style.width  = w + 'px';
    panel.style.height = h + 'px';
    panel.style.left = px((vw - w) / 2) + 'px';
    panel.style.top  = px((vh - h) / 2) + 'px';
  }

  function open(src, label){
    if (frame.getAttribute('src') !== src) frame.setAttribute('src', src);
    reader.setAttribute('aria-label', label);
    lastFocus = document.activeElement;
    /* Hide the page before the overlay is revealed, never after: the backdrop
       is composited the moment it appears, and on iOS that snapshot can
       outlive a later change. */
    document.body.classList.add('cl-reading');
    document.body.style.overflow = 'hidden';
    reader.hidden = false;
    snap();
    close.focus();
  }

  function shut(){
    if (reader.hidden) return;
    reader.hidden = true;
    document.body.style.overflow = '';
    document.body.classList.remove('cl-reading');
    if (lastFocus) lastFocus.focus();
  }

  Array.prototype.forEach.call(document.querySelectorAll('[data-reader]'), function(b){
    b.addEventListener('click', function(e){
      e.preventDefault();
      open(b.getAttribute('data-reader'), b.getAttribute('data-label'));
    });
  });
  close.addEventListener('click', shut);
  window.addEventListener('resize', snap);
  document.addEventListener('keydown', function(e){ if (e.key === 'Escape') shut(); });
  /* A click on the dim surround, but not inside the panel, closes it. */
  reader.addEventListener('click', function(e){ if (e.target === reader) shut(); });
  /* Escape pressed inside the frame cannot reach this document directly. */
  window.addEventListener('message', function(e){ if (e.data === 'close-reader') shut(); });
})();
</script>
"""

# ------------------------------------------------------------------ build ----

def build():
    src = (DESIGN / 'index.html').read_text()
    mapping, img_bytes = build_images()
    s = src

    # 1. Images -------------------------------------------------------------
    for old, new in mapping.items():
        if old.startswith('extra:'):
            continue
        s = sub1(s, f'src="{old}"', f'src="{new}"', f'image {old}')

    # Everything but the hero is below the fold. The hero is the one image
    # worth fetching eagerly, so it is left alone and the rest are deferred.
    hero = mapping['assets/hero.jpg']
    n_lazy = 0
    def lazify(m):
        nonlocal n_lazy
        tag = m.group(0)
        if hero in tag or 'loading=' in tag:
            return tag
        n_lazy += 1
        return tag[:-1] + ' loading="lazy">'
    s = re.sub(r'<img\b[^>]*>', lazify, s)
    if n_lazy != 12:
        fail(f'expected to defer 12 images, deferred {n_lazy}')

    # 2. Fonts --------------------------------------------------------------
    s = sub1(s,
        '<link rel="preconnect" href="https://fonts.googleapis.com">\n'
        '<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>\n'
        '<link rel="stylesheet" href="https://fonts.googleapis.com/css2?'
        'family=Josefin+Sans:wght@400;600;700&family=Kaushan+Script&display=swap">\n',
        '<link rel="preload" href="fonts/josefin-sans-latin.woff2" as="font" type="font/woff2" crossorigin>\n'
        '<link rel="preload" href="fonts/kaushan-script-latin.woff2" as="font" type="font/woff2" crossorigin>\n',
        'Google Fonts links')
    s = sub1(s, '<style>\n', '<style>' + FONT_CSS, 'stylesheet start')

    # 3. Sharing metadata ---------------------------------------------------
    meta = (
        # Kept in step with the hero standfirst on purpose: this is the line
        # that shows in a search result and in a shared link, so it should say
        # what the page says.
        '<meta name="description" content="Cook\u2019s Lagoon: a thatch-roofed beach bar '
        'in French Polynesia with stunning views, a secret recipe box on the back bar, and two bartenders '
        'who keep it all running. Home of the comic Cinnamon &amp; Honey.">\n'
        '<meta property="og:title" content="Cook\u2019s Lagoon | Cinnamon &amp; Honey">\n'
        '<meta property="og:description" content="Is it magic, or is it just the booze? '
        'Home of the comic Cinnamon &amp; Honey.">\n'
        f'<meta property="og:image" content="https://bangbamboom.com/{SHARE_CARD}">\n'
        '<meta property="og:image:width" content="1200">\n'
        '<meta property="og:image:height" content="630">\n'
        '<meta property="og:image:alt" content="A vintage Paradise Air boarding pass to '
        'Cook\u2019s Lagoon, French Polynesia, printed over a lagoon, a palm and a '
        'thatched beach bar at sunset.">\n'
        '<meta property="og:url" content="https://bangbamboom.com/cooks-lagoon/">\n'
        '<meta property="og:type" content="website">\n'
        '<meta name="twitter:card" content="summary_large_image">\n'
    )
    # The card is not produced by this build, so check it is actually there
    # rather than shipping a page whose preview silently 404s.
    if not (ROOT / SHARE_CARD).exists():
        fail(f'share card missing: {SHARE_CARD}')
    anchor = '<link rel="preload" href="fonts/josefin-sans-latin.woff2"'
    s = sub1(s, anchor, meta + anchor, 'head metadata anchor')

    # 4. Back links to the main site ----------------------------------------
    s = sub1(s, '<a href="#">&larr; Bang! Bam! Boom!</a>',
                '<a href="../">&larr; Bang! Bam! Boom!</a>', 'nav back link')
    s = sub1(s,
        '<a href="#" style="font-weight: 700; letter-spacing: .08em; text-transform: uppercase; font-size: 14px">&larr; Back to Bang! Bam! Boom!</a>',
        '<a href="../" style="font-weight: 700; letter-spacing: .08em; text-transform: uppercase; font-size: 14px">&larr; Back to Bang! Bam! Boom!</a>',
        'footer back link')

    # 5. Ken's copy revisions -----------------------------------------------
    s = sub1(s, HERO_OLD, HERO_NEW, 'hero standfirst')
    s = sub1(s, EYEBROW_OLD, EYEBROW_NEW, 'hero eyebrow')
    s = sub1(s, HEADING_OLD, HEADING_NEW, 'story-of-the-bar heading')
    s = sub1(s, STORY_OLD, STORY_NEW, 'story-of-the-bar paragraph')
    s = sub1(s, RULE_OLD, RULE_NEW, 'house-rule paragraph')
    s = sub1(s, CAPTION_OLD, CAPTION_NEW, 'interior caption')
    s = sub1(s, STOOL_OLD, STOOL_NEW, 'cast heading')

    for old, new, what in ((CINNAMON_OLD, CINNAMON_NEW, 'Cinnamon'),
                           (HONEY_OLD, HONEY_NEW, 'Honey'),
                           (WALT_OLD, WALT_NEW, 'Walt'),
                           (MARCUS_OLD, MARCUS_NEW, 'Marcus'),
                           (TEVA_OLD, TEVA_NEW, 'Teva'),
                           (CATS_OLD, CATS_NEW, 'Tiger and Cyclone')):
        s = sub1(s, old, new, f'{what} description')
    s = sub1(s, TEVA_LABEL_OLD, TEVA_LABEL_NEW, 'Teva role label')
    for drop, what in ((CINNAMON_DROP, 'Cinnamon'), (HONEY_DROP, 'Honey')):
        s = sub1(s, drop, '', f'{what} second paragraph')

    # The cast cards go from 180x220 to 180x252, which is 5:7. Ken re-shot the
    # portraits at 5:7 on 26 December 2026 and wants them shown whole; in the
    # old 0.82 box, cover would have eaten the bottom quarter of each one.
    # Both occurrences are the two portraits — nothing else on the page is
    # 220px tall — so this is a sweep rather than two anchored edits.
    if s.count('height: 220px') != 2:
        fail(f"expected 2 portrait cards at 220px, found {s.count('height: 220px')}")
    s = s.replace('height: 220px', 'height: 252px')

    # The rest of the cast follows them to 5:7: the three regulars were square
    # and the two cats were 1:2, both of which would have taken a bite out of
    # a 5:7 portrait. Counts are asserted because these are sweeps.
    for old_ar, n in (('aspect-ratio: 1 / 1', 3), ('aspect-ratio: 1 / 2', 2)):
        if s.count(old_ar) != n:
            fail(f'expected {n} cards at {old_ar}, found {s.count(old_ar)}')
        s = s.replace(old_ar, 'aspect-ratio: 5 / 7')

    # Safari will not give the three regulars a 5:7 box from aspect-ratio.
    # Measured: the picture comes out 226x384, and 384 x 5/7 is 274 — the
    # panel's *border-box* width, padding included, where the image's own
    # content width is 226. So the ratio is resolved against the wrong number
    # and the picture ends up too tall, which makes object-fit:cover throw
    # away 48px of width, a fifth of the portrait. Wrapping the image in a
    # div that also used aspect-ratio inherited the same bug.
    #
    # padding-bottom:140% is the pre-aspect-ratio way of holding a box open
    # (7/5 of the width, expressed as a percentage of it) and percentage
    # padding does resolve against the content width, so it lands exactly.
    # Measured after this change: 226x316, ratio 0.714, nothing trimmed.
    #
    # The cats are left alone: they sit in a different box and already come
    # out at 0.714 from aspect-ratio.
    def pad_box(markup, who):
        old_style = ('style="width: 100%; aspect-ratio: 5 / 7; object-fit: cover; '
                     'object-position: top; border-radius: 8px"')
        if old_style not in markup:
            fail(f'{who}: portrait style not where it was expected')
        inner = markup.replace(old_style,
            'style="position: absolute; top: 0; left: 0; width: 100%; height: 100%; '
            'object-fit: cover; object-position: top; display: block"')
        return ('<div style="position: relative; width: 100%; padding-bottom: 140%; '
                'overflow: hidden; border-radius: 8px">' + inner + '</div>')

    for who in ('Walt', 'Marcus', 'Teva'):
        m = re.search(r'<img [^>]*alt="' + who + r':[^"]*"[^>]*>', s)
        if not m:
            fail(f'{who}: portrait img not found')
        s = s[:m.start()] + pad_box(m.group(0), who) + s[m.end():]

    # The cats, in one picture. They were two 5:7 portraits side by side,
    # which at half a card wide came out 109x153 against the regulars' 226x316
    # — so much smaller that this card's text began a hundred-odd pixels above
    # everyone else's and the row stopped reading as one set. Stretching the
    # pair to the regulars' height instead meant cropping each to a 109-wide
    # slot: measured, that showed 48% of each cat and took both tails off.
    #
    # Ken drew them as a single 5:7 portrait instead, so this card is now built
    # exactly like Walt's, Marcus's and Teva's — same box, same padding-bottom
    # trick, nothing cropped. The two separate assets are skipped entirely
    # (see SKIP_ASSETS), so their src attributes are never rewritten and the
    # whole block below is replaced wholesale.
    i = s.index('<div style="display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); '
                'gap: 8px">')
    if 'cyclone' not in s[i:i + 900]:
        fail('the cat block is not where it was expected')
    j = s.index('</div>', s.index('cyclone', i)) + len('</div>')
    s = s[:i] + (
        '<div style="position: relative; width: 100%; padding-bottom: 140%; '
        'overflow: hidden; border-radius: 8px">'
        f'<img src="{mapping["extra:cats"]}" '
        'alt="Tiger and Cyclone, the bar cats: a striped ginger tabby with '
        'half-closed eyes, cheek to cheek with a black and white cat" '
        'style="position: absolute; top: 0; left: 0; width: 100%; height: 100%; '
        'object-fit: cover; object-position: top; display: block" loading="lazy">'
        '</div>') + s[j:]

    # Two alt texts described the old art. Ken's new portraits show Teva with
    # his hair loose rather than tied back, and neither he nor Walt is doing
    # what the old text says, so the descriptions are brought back in line.
    s = sub1(s, 'Teva: dark hair tied back, a carved bone pendant, a wide smile',
                'Teva: dark wavy hair to his shoulders, a carved bone hook pendant, '
                'a quiet smile', 'Teva alt text')
    s = sub1(s, 'Walt: an old man with a white beard and a battered straw hat, laughing',
                'Walt: an old man with a white beard and a battered straw hat, smiling',
                'Walt alt text')

    # 5b. The Cinnamon & Honey poster ---------------------------------------
    # Ken's key art, added 26 December 2026. It sits in the Cinnamon & Honey
    # section, not the hero, and that was a considered choice: the hero's job
    # on this page is to establish the bar, and its image slot is landscape,
    # carries mix-blend-mode:multiply and a right-edge mask fade -- three
    # treatments that all fight a dark 2:3 poster with a hard rectangular edge.
    #
    # Laid out as a left rail with the heading and both character cards to its
    # right. Measured in Safari: that keeps the whole section inside one 1440px
    # screen, against 1342px for a centred poster. The two cards drop to a
    # single column as a result, which also gives their descriptions a better
    # line length than the two-up they replace. The poster sits level with the
    # two cards rather than with the heading -- see RAIL_CSS for how and why.
    #
    # The white margin baked into the PNG is kept rather than cropped. Ken
    # evened it up on 26 December 2026 (it was 104px at the bottom against
    # ~23px elsewhere, and he extended the artwork rather than just trimming
    # the white) and chose on the same day to show the poster as a mounted
    # print. Hence border-radius 4px, which rounds the mount; bare art on this
    # page uses 10px. Do not "fix" this by cropping to the artwork.
    #
    # The script heading stays, so "Cinnamon & Honey" appears both in the
    # poster's logotype and as the h2. Side by side on desktop that reads fine.
    # Stacked on a phone the two sit one above the other; Ken saw that render
    # and kept the heading anyway.
    i = s.index('id="girls"')
    end = s.index('</section>', i)
    sec = s[i:end]

    head_open = '<div style="display: flex; flex-direction: column; gap: 12px">'
    grid_open = ('<div style="display: grid; grid-template-columns: '
                 'repeat(auto-fit, minmax(320px, 1fr)); gap: 32px">')
    tail = '</div>\n</div>'
    for what, needle in (('heading block', head_open), ('card grid', grid_open)):
        if sec.count(needle) != 1:
            fail(f'the Cinnamon & Honey {what} is not where it was expected')

    h0 = sec.index(head_open)
    g0 = sec.index(grid_open)
    h1 = sec.index('</div>\n' + grid_open) + len('</div>')
    g1 = sec.rindex(tail) + len('</div>')
    head, grid = sec[h0:h1], sec[g0:g1]
    # One column, because the cards now share the row with the poster.
    grid = grid.replace('repeat(auto-fit, minmax(320px, 1fr))', '1fr', 1)

    # Added after the lazy-loading sweep in step 1, so it carries its own
    # loading attribute. It is well below the fold.
    poster = (f'<img src="{mapping["extra:poster"]}" '
              'alt="Poster for the comic Cinnamon and Honey, from creator Kendrick '
              'Wallace: at a beach bar in paradise. Honey in the foreground with a '
              'plumeria in her hair, Cinnamon behind her raising a cocktail shaker, '
              'the lagoon at sunset behind them" '
              'style="display: block; width: 100%; height: auto; border-radius: 4px; '
              'box-shadow: 0 18px 50px rgba(0,0,0,.45)" loading="lazy">')

    rail = ('<div class="cl-rail">\n'
            f'<div class="cl-rail-poster">{poster}</div>\n'
            f'<div class="cl-rail-head">{head}</div>\n'
            f'<div class="cl-rail-cards">{grid}</div>\n</div>')

    s = s[:i] + sec[:h0] + rail + sec[g1:] + s[end:]

    # 6. Issue buttons ------------------------------------------------------
    # Both issue articles carry the same placeholder button markup, so they
    # are replaced in document order: the first is Issue 1, the second Issue
    # 2. Since 1 January 2027 they get the same pair of buttons as each
    # other -- Issue 2 used to carry a release date here instead, because it
    # was neither readable on the site nor for sale. Now it is both.
    #
    # The reader link is a real href as well as a data-reader, so it still
    # works with the overlay's script disabled; step 9's handler calls
    # preventDefault when it is not.
    buttons = ('<div style="display: flex; flex-wrap: wrap; gap: 12px; margin-top: 6px">'
               '<a class="btn btn-gold" href="#">Read it here</a>'
               '<a class="btn btn-ghost" href="#">On Kindle</a></div>')
    if s.count(buttons) != 2:
        fail(f'expected 2 issue button blocks, found {s.count(buttons)}')

    # The two placeholders are identical, so sub1's exactly-one rule cannot
    # be used inside the loop; the count above does that job once, and the
    # check below confirms both were consumed.
    for n in (1, 2):
        if n not in READER_SRC or n not in READER_LABEL or n not in KINDLE:
            fail(f'issue {n} is missing a reader source, label or Kindle link')
        if not (ROOT / READER_SRC[n].replace('../', '', 1)).is_file():
            fail(f'issue {n} reader is missing: {READER_SRC[n]}')
        s = s.replace(buttons,
                      '<div style="display: flex; flex-wrap: wrap; gap: 12px; margin-top: 6px">'
                      f'<a class="btn btn-gold" href="{READER_SRC[n]}" '
                      f'data-reader="{READER_SRC[n]}" '
                      f'data-label="{READER_LABEL[n]}">Read it here</a>'
                      f'<a class="btn btn-ghost" href="{KINDLE[n]}" target="_blank" '
                      'rel="noopener">On Kindle</a></div>', 1)
    if buttons in s:
        fail('an issue button placeholder was left unfilled')

    # 6b. Issue 1's first review ---------------------------------------------
    # At the foot of the issues section rather than inside Issue 1's own card:
    # the grid's three columns are independent, so a quote hung under one of
    # them would simply make that column taller than its neighbours, and the
    # row stops reading as a set of three. Across the bottom it belongs to the
    # section, and the kicker says which issue it is about.
    #
    # Josefin Sans, not the Kaushan Script this page uses for display. Kaushan
    # is a brush face and every other place it appears is seven words or
    # fewer; this is thirty, with a word in caps inside it, and it turns to
    # mush. The script stays for headings.
    #
    # The rule above it is the section's own gold at 22%, not a grey hairline,
    # which on #0B0806 is the same mistake as --rule on the front page: a
    # border nobody can see is not a quiet border, it is an absent one.
    i = s.index('id="issues"')
    end = s.index('</section>', i)
    tail = '</div>\n</div>\n'
    if not s[:end].endswith(tail):
        fail('the issues section does not close the way step 6b expects')
    cut = end - len('</div>\n')

    quote = (
        '<figure style="margin: 0; width: 100%; max-width: 780px; display: flex; '
        'flex-direction: column; align-items: center; gap: 16px; text-align: center; '
        'border-top: 1px solid rgba(243,214,138,.22); padding-top: 44px">\n'
        '<div style="font-weight: 700; letter-spacing: .14em; text-transform: uppercase; '
        f'font-size: 14px; color: #F3D68A">Issue #1 reviewed &middot; {REVIEW["score"]}</div>\n'
        '<blockquote style="margin: 0; font-size: clamp(21px, 2.4vw, 26px); line-height: 1.45">'
        f'&ldquo;{REVIEW["quote"]}&rdquo;</blockquote>\n'
        f'<figcaption style="font-size: 16px; color: #C2AE8C">{REVIEW["author"]}, '
        f'<a href="{REVIEW["url"]}" target="_blank" rel="noopener">{REVIEW["outlet"]}</a>'
        '</figcaption>\n</figure>\n'
    )
    s = s[:cut] + quote + s[cut:]

    # 7. Remove the timeline ------------------------------------------------
    # Dropped on Ken's instruction, 25 December 2026. Two of its four entries
    # were the premises of Issues 1 and 2, sitting above the section that sells
    # those issues — the page was answering the question its comics ask. The
    # opening paragraph already carries the backstory. The interior photo is
    # the only thing left in the row, and its flex-grow takes it full width.
    tl_start = '<div style="flex: 1 1 420px; min-width: 0; display: flex; flex-direction: column; gap: 28px">'
    if s.count(tl_start) != 1:
        fail(f'expected 1 timeline block, found {s.count(tl_start)}')
    a = s.index(tl_start)
    b = s.index('<figure style="flex: 1.2 1 460px', a)
    block = s[a:b]
    if block.count('flex: 0 0 96px') != 4:
        fail(f'timeline block holds {block.count("flex: 0 0 96px")} entries, expected 4')
    s = s[:a] + s[b:]

    # 8. The drinks section -------------------------------------------------
    # Ken supplied a Stolen Idol recipe card on 25 December 2026 to match the
    # Pele's Kiss one, so the drink stops being HTML text in a box and becomes
    # a card like its sibling. Rebuilt rather than patched: the two cards only
    # read as a pair side by side, which the old copy-beside-image row had no
    # room for. The copy moves above them.
    #
    # Both cards are transparent PNGs with torn paper edges, so the shadow is
    # a drop-shadow filter rather than a box-shadow — a box-shadow would draw
    # a hard rectangle behind an irregular shape.
    #
    # Note the old HTML card said the drink goes "into a tiki mug" while Ken's
    # card says "a rocks glass". Using the card settles it; the contradiction
    # would have shipped if both were shown.
    d_start = s.index('<section id="drinks"')
    d_end = s.index('</section>', d_start) + len('</section>')
    old_drinks = s[d_start:d_end]
    for marker in ('Stolen Idol', 'The drinks are real.', 'tiki mug', 'drink responsibly'):
        if marker not in old_drinks:
            fail(f'drinks section no longer contains "{marker}"')
    # The shadow is deliberately small. The design's original was a 34px-blur
    # box-shadow, but that sat behind an opaque trimmed rectangle, so almost
    # all of it was hidden under the card. On a transparent torn-edge PNG a
    # drop-shadow follows the alpha and the whole soft halo shows, which read
    # as a grey field around the card. Measured against the sand: 14px/28px
    # at .38 put a 34px halo reaching 225 against a 245 background; this puts
    # a 10px halo reaching 239, which lifts the paper without staining it.
    #
    # Worth knowing if you change it: Safari under WebDriver does not
    # composite this filter into a full-page screenshot, so the automated
    # shots show no shadow at all whatever the value. It does render when the
    # image is screenshotted on its own, which is how the numbers above were
    # measured. Judge it on a real screen.
    card = ('flex: 0 1 480px; width: 480px; min-width: 0; '
            'filter: drop-shadow(0 8px 16px rgba(43,26,16,.22))')
    new_drinks = (
        '<section id="drinks" style="padding: 88px 32px">\n'
        '<div style="max-width: 1180px; margin: 0 auto; display: flex; flex-direction: column; gap: 44px">\n'
        '<div style="display: flex; flex-direction: column; gap: 20px; max-width: 720px">\n'
        '<div style="font-weight: 700; letter-spacing: .18em; text-transform: uppercase; font-size: 15px; color: #B32A18">From Dado&rsquo;s recipe box</div>\n'
        '<h2 style="margin: 0; font-family: \'Kaushan Script\', cursive; font-weight: 400; font-size: clamp(40px, 5vw, 60px); line-height: 1.05; color: #1F6F6B">The drinks are real.</h2>\n'
        '<p style="margin: 0">Each issue ends with the recipe that caused all the trouble. '
        'Make them at home. We take no responsibility for what happens before sunrise.</p>\n'
        '</div>\n'
        '<div style="display: flex; flex-wrap: wrap; gap: 44px 64px; align-items: flex-start; justify-content: center">\n'
        f'<img src="{mapping["assets/recipe.jpg"]}" alt="A stained, handwritten recipe card for '
        'Pele&rsquo;s Kiss from Dado&rsquo;s recipe box, with the recipe for Dado&rsquo;s Mix number 6" '
        f'style="transform: rotate(-2deg); {card}" loading="lazy">\n'
        f'<img src="{mapping["extra:idol"]}" alt="A stained, handwritten recipe card for the Stolen '
        'Idol from Dado&rsquo;s recipe box, with instructions for the flaming lime shell" '
        f'style="transform: rotate(2deg); {card}" loading="lazy">\n'
        '</div>\n'
        '<p style="margin: 0; font-size: 16px; color: #5A4330; text-align: center">Please drink '
        'responsibly, and blow out the lime shell before you sip.</p>\n'
        '</div>\n'
        '</section>')
    s = s[:d_start] + new_drinks + s[d_end:]

    # 9. The reader overlay -------------------------------------------------
    # overflow-x:clip, not the design's overflow:hidden. `hidden` makes this div
    # a scroll container, and a sticky child of a scroll container that never
    # itself scrolls never sticks — measured: the nav left the viewport
    # entirely, top at -1200 after a 1200px scroll. `clip` does the same
    # horizontal clipping without creating a scroll container, and leaves the
    # vertical axis visible. See STICKY_CSS.
    s = sub1(s, '<div style="width: 100%; overflow: hidden">',
                '<div class="cl-page" style="width: 100%; overflow-x: clip">', 'page wrapper')
    s = sub1(s, '</style>', READER_CSS + RAIL_CSS + STICKY_CSS + '</style>', 'stylesheet end')
    s = sub1(s, '</body>', READER_HTML + READER_JS + '</body>', 'body end')

    # 11. Refuse an apostrophe Netlify would mangle --------------------------
    # See READER_LABEL. Any <a> whose href ends .html gets re-serialised on
    # deploy, so a raw ' anywhere in that tag silently truncates an attribute
    # on the live site and nowhere else. Caught here, because no test of the
    # built file can see it: the damage is done after this page is served.
    for m in re.finditer(r'<a\b[^>]*>', s):
        tag = m.group(0)
        if re.search(r'href="[^"]*\.html"', tag) and "'" in tag:
            fail('a raw apostrophe in a link Netlify will rewrite; use '
                 f'&rsquo; instead: {tag}')

    # 10. Refuse to ship anything that phones out ----------------------------
    # Two different risks, so two different rules. They used to share one
    # allowlist, which was looser than it looked: it would have let a Kindle
    # URL through as a src as readily as as a link.
    #
    # src= is this page loading something from somebody else's server: a font,
    # a script, an image. That is what the no-CDN rule is about -- a reader
    # should not depend on a third party staying up, and nobody else should
    # get told who is reading. There is no src this page may ever carry, so
    # there is no allowlist here.
    #
    # href= is the reader choosing to leave, which is not the same thing: the
    # browser fetches nothing until they click. Those are allowed, but only
    # the ones named below, so a stray link still has to be put here on
    # purpose rather than arriving by accident.
    loads = re.findall(r'src="(https?://[^"]+)"', s)
    if loads:
        fail(f'the page loads something off-site: {loads}')
    links = re.findall(r'href="(https?://[^"]+)"', s)
    allowed = tuple(KINDLE.values()) + (REVIEW['url'],)
    stray = [u for u in links if not u.startswith(allowed)]
    if stray:
        fail(f'off-site links that are not on the allowlist: {stray}')

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUT_DIR / 'index.html').write_text(s)
    return len(s), img_bytes, len(mapping)


if __name__ == '__main__':
    n, img_bytes, n_img = build()
    print(f'cooks-lagoon/index.html  {n:,} bytes')
    print(f'images/cooks-lagoon/     {n_img} files, {img_bytes // 1024:,}K')
