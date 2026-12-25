#!/usr/bin/env python3
"""Add pinch/double-tap/wheel/button zoom to a reader.

The site's reader comes from the app, so anything the site adds has to be a
patch that can be re-applied after a refresh rather than a hand edit. This is
that patch. refresh-reader-template.py calls apply() last; it can also be run
on its own against an already-built template:

    tools/zoom-patch.py tools/reader-template.html

Why it is shaped this way
-------------------------
StPageFlip and Panzoom both want the pointer, and StPageFlip reads only
changedTouches[0] — it has no multitouch at all, so a pinch looks to it like a
one-finger page-turn drag. The two are kept apart like this:

  * At rest, StPageFlip owns the pointer and the reader behaves exactly as it
    did before. Panzoom is bound but panOnlyWhenZoomed keeps it quiet, and its
    handleStartEvent is overridden because the stock one calls preventDefault,
    which would swallow the page turn.
  * The moment a second finger lands, any fold in progress is cancelled and
    StPageFlip's handlers are detached, so Panzoom has the gesture to itself.
  * Back at scale 1 the handlers go back on and turning resumes.

Verified against the real libraries rather than read off the minified source:
ui.setHandlers() re-reads this.onTouchStart at call time, and
pf.userStop(pos, abandon) cancels a fold — abandon=true when the reader has
not moved far enough to fold, or StPageFlip would treat the pinch as a turn.
"""
import pathlib
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
VENDOR = HERE / 'vendor' / 'panzoom-4.6.2.min.js'

MARK = 'bangbamboom.com: zoom'   # idempotence guard

CSS = """
/* ---- zoom (bangbamboom.com) ---- */
/* #pz fills the stage rather than hugging the book, and centres it the way
   the stage used to. That matters for contain:'outside': if the box only hugged
   the letterboxed book, Panzoom would scale it up to cover the stage and the
   reader would open at 119% instead of 100%. Filling the stage makes scale 1
   already a cover, so contain only ever bounds the pan. Panzoom transforms
   this box, which leaves #book and #flipbook free to keep their own transform
   for the centred lone cover. */
#pz{position:absolute;inset:0;display:flex;align-items:center;justify-content:center;transform-origin:50% 50%}
#stage{overflow:hidden}
.zoomctl{display:flex;align-items:center;gap:6px;justify-self:end}
/* In the site's overlay a Close button floats over the footer's right-hand
   end, so leave room for it — but only there. Opened on its own the reader
   has no such button, and the gap would just look like a mistake. */
body.framed .zoomctl{padding-right:86px}
/* A phone cannot hold the title, the page nav, the zoom control and — in the
   site's overlay — the Close button floating over the bar's right-hand end.
   Measured on a 402px-wide frame: who 69 + nav 139 + zoom 124 + Close 86 does
   not fit, and the title already wrapped to three lines before zoom existed.
   So on a phone the title and the percentage readout go, leaving the page
   count (which says the same thing) and the two buttons. */
@media (max-width:620px){
  footer .who{display:none}
  footer .zoomctl .pct{display:none}
  /* Two columns, not three with a zero-width first: display:none takes .who
     out of the grid altogether, so a three-column rule would push .nav into
     the empty column and clip the page count. */
  footer{grid-template-columns:1fr auto;gap:8px;padding:0 8px}
}
.zoomctl .pct{min-width:4ch;text-align:right;font-variant-numeric:tabular-nums;color:#A99E90}
body.zoomed .tap{display:none}
/* While zoomed the finger pans, so show that it is grabbable. */
body.zoomed #pz{cursor:grab}
body.zoomed #pz:active{cursor:grabbing}
"""

CONTROLS = (
    '<span class="zoomctl">'
    '<button class="turn" id="zout" type="button" title="Zoom out (\u2212)" aria-label="Zoom out">'
    '<svg viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true">'
    '<path d="M4 10h12"/></svg></button>'
    '<span class="pct" id="zpct">100%</span>'
    '<button class="turn" id="zin" type="button" title="Zoom in (+)" aria-label="Zoom in">'
    '<svg viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true">'
    '<path d="M10 4v12M4 10h12"/></svg></button>'
    '</span>'
)

SCRIPT = r"""
<script>/* bangbamboom.com: zoom. Pinch, double-tap, wheel, the footer buttons,
   and + / - / 0. Turning is disabled while zoomed in; the arrows and keys drop
   back to the whole page first, so a turn always animates an unscaled book. */
(function(){
  if(!window.Panzoom) return;
  var pzEl=document.getElementById('pz'), stage=document.getElementById('stage');
  if(!pzEl) return;
  // Panzoom steps by scale*exp(step), so ln(1.5) is a clean 1.5x a press:
  // 100 -> 150 -> 225 -> 300%, landing exactly on the ceiling.
  var MIN=1, MAX=3, STEP=Math.log(1.5);
  var pct=document.getElementById('zpct'),
      zin=document.getElementById('zin'), zout=document.getElementById('zout');

  var pz=Panzoom(pzEl,{
    minScale:MIN, maxScale:MAX, step:STEP,
    panOnlyWhenZoomed:true,     // at rest a drag is a page turn, never a pan
    contain:'outside',
    cursor:'',                  // the cursor is ours, via body.zoomed
    // The stock handler calls preventDefault/stopPropagation, which would eat
    // the page-turn gesture. Panzoom needs none of that here.
    handleStartEvent:function(){}
  });

  var pf=window.__pf||null, ui=pf&&pf.getUI?pf.getUI():null;
  var zoomed=false, detached=false;

  function detach(){ if(ui&&!detached){ ui.removeHandlers(); detached=true; } }
  function attach(){ if(ui&&detached){ ui.setHandlers(); detached=false; } }

  // Cancel a fold already under way. userStop(pos, abandon): with abandon the
  // gesture is simply dropped; without it a moved page snaps back, but an
  // unmoved one would be read as a turn — hence abandon = !isUserMove.
  function cancelFold(){
    if(!pf||!pf.isUserTouch) return;
    try{ pf.userStop(pf.mousePosition||{x:0,y:0}, !pf.isUserMove); }catch(e){}
  }

  function scale(){ return pz.getScale(); }
  function readout(){ if(pct) pct.textContent=Math.round(scale()*100)+'%';
    if(zin) zin.disabled=scale()>=MAX-.001;
    if(zout) zout.disabled=scale()<=MIN+.001; }

  pzEl.addEventListener('panzoomchange',function(e){
    var z=e.detail.scale>MIN+.01;
    if(z!==zoomed){
      zoomed=z;
      document.body.classList.toggle('zoomed',z);
      if(z) detach(); else attach();
    }
    readout();
  });

  function reset(){ pz.reset({animate:false}); }

  // A pinch: the first finger has already reached StPageFlip as a one-finger
  // drag, so stop that fold before Panzoom takes the gesture. Capture phase,
  // so this runs before anything downstream.
  stage.addEventListener('touchstart',function(e){
    if(e.touches && e.touches.length>1){ cancelFold(); detach(); }
  },{capture:true,passive:true});
  // Back to one finger and no zoom: hand the pointer back.
  document.addEventListener('touchend',function(e){
    if(e.touches && e.touches.length===0 && !zoomed) attach();
  },{passive:true});

  // Double-tap / double-click: in to 2x at that spot, or back out if already in.
  function toggleAt(cx,cy){
    if(scale()>MIN+.01) pz.reset({animate:true});
    else pz.zoomToPoint(2,{clientX:cx,clientY:cy},{animate:true});
  }
  stage.addEventListener('dblclick',function(e){ toggleAt(e.clientX,e.clientY); });
  var lastTap=0,lastX=0,lastY=0;
  stage.addEventListener('touchend',function(e){
    if(e.touches.length) return;
    var t=e.changedTouches&&e.changedTouches[0]; if(!t) return;
    var now=Date.now();
    if(now-lastTap<300 && Math.abs(t.clientX-lastX)<30 && Math.abs(t.clientY-lastY)<30){
      cancelFold(); toggleAt(t.clientX,t.clientY); lastTap=0;
    } else { lastTap=now; lastX=t.clientX; lastY=t.clientY; }
  },{passive:true});

  stage.addEventListener('wheel',function(e){ e.preventDefault(); pz.zoomWithWheel(e); },{passive:false});

  if(zin) zin.onclick=function(){ pz.zoomIn({animate:true}); };
  if(zout) zout.onclick=function(){ pz.zoomOut({animate:true}); };

  // Turning drops back to the whole page first. Capture phase for the keys so
  // the scale is already 1 by the time the reader's own handler turns.
  var TURNKEYS={ArrowLeft:1,ArrowRight:1,' ':1,PageUp:1,PageDown:1,Home:1,End:1};
  document.addEventListener('keydown',function(e){
    if(e.key==='+'||e.key==='='){ e.preventDefault(); pz.zoomIn({animate:true}); return; }
    if(e.key==='-'||e.key==='_'){ e.preventDefault(); pz.zoomOut({animate:true}); return; }
    if(e.key==='0'){ e.preventDefault(); reset(); return; }
    if(zoomed && TURNKEYS[e.key]) reset();
  },{capture:true});
  var prevB=document.getElementById('prev'), nextB=document.getElementById('next');
  [prevB,nextB].forEach(function(b){
    if(!b) return; var orig=b.onclick;
    b.onclick=function(ev){ if(zoomed) reset(); if(orig) return orig.call(b,ev); };
  });
  // The window changing shape invalidates the pan, so start over from whole.
  addEventListener('resize',function(){ if(zoomed) reset(); });

  // Only in the site's overlay does a Close button sit over the footer.
  if(parent!==window) document.body.classList.add('framed');

  readout();
  window.__pz=pz;   // for the tests
})();
</script>
"""


def apply(s: str) -> str:
    """Inject zoom into a reader document. Raises if an anchor is missing."""
    if MARK in s:
        raise SystemExit('refusing: this reader already has the zoom patch')

    lib = VENDOR.read_text(encoding='utf-8')
    assert 'Panzoom 4.6.2' in lib, 'the vendored panzoom is not 4.6.2'
    assert 'Permission is hereby granted' in lib, 'the vendored panzoom lost its licence'

    def sub1(old, new, what):
        nonlocal s
        n = s.count(old)
        assert n == 1, f'{what}: expected 1 match, found {n}'
        s = s.replace(old, new)

    # 1. Wrap the book so Panzoom has something of its own to transform. Both
    #    #book and #flipbook keep their own transforms, which is why the wrap
    #    has to go round the outside rather than on them.
    sub1('<div id="stage"><div id="book">',
         '<div id="stage"><div id="pz"><div id="book">', 'stage open')
    sub1('<div id="flipbook" hidden></div></div>',
         '<div id="flipbook" hidden></div></div></div>', 'stage close')

    # 2. Styles, right before the stylesheet ends.
    sub1('</style></head>', CSS + '</style></head>', 'stylesheet end')

    # 3. The +/- control, in the footer's empty right-hand column.
    #    The footer is a three-column grid and already ends with an empty span
    #    holding the right-hand column open. The control goes inside it; adding
    #    a fourth child instead would wrap to a second row and be clipped by
    #    the footer's fixed 44px height.
    sub1('<span></span></footer>', CONTROLS + '</footer>', 'footer right-hand column')

    # 4. The behaviour, after the reader's own script has run and set __pf.
    lib_tag = '<script>' + lib + '</script>\n'
    sub1('</body>', lib_tag + SCRIPT + '</body>', 'body end')

    assert MARK in s, 'the patch did not take'
    assert 'id="pz"' in s, 'the panzoom wrapper is missing'
    for bad in re.findall(r'<(?:script|link)[^>]*(?:src|href)="(?:https?:)?//[^"]*"', s):
        raise SystemExit(f'refusing: the reader would load something off-site: {bad}')
    return s


def main(argv):
    if len(argv) != 2:
        sys.exit(__doc__)
    p = pathlib.Path(argv[1])
    out = apply(p.read_text(encoding='utf-8'))
    p.write_text(out, encoding='utf-8')
    print(f'zoom added to {p} ({p.stat().st_size} bytes)')


if __name__ == '__main__':
    main(sys.argv)
