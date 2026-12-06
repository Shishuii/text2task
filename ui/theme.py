"""Look and small HTML pieces for the dashboard.

Light, loud and friendly: cool paper background, indigo ink outlines with hard offset shadows,
sticker colours. Folders are the one big visual idea; everything else stays quiet.
"""
from __future__ import annotations

import base64
import html
import io
from pathlib import Path

import streamlit as st

INK = "#1D1A4A"
PAPER = "#F2F3FB"
LILAC = "#A58BFF"
LIME = "#D4F74A"
CORAL = "#FF7466"
BUTTER = "#FFE27A"
MINT = "#9DEFCB"
SKY = "#8FD8FF"
MUTED = "#5C5A7E"

CSS = f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=Bricolage+Grotesque:opsz,wght@12..96,400..800&display=swap');
:root {{ --ink:{INK}; --paper:{PAPER}; --lilac:{LILAC}; --lime:{LIME}; --coral:{CORAL};
        --butter:{BUTTER}; --mint:{MINT}; --sky:{SKY}; --muted:{MUTED}; }}
html, body, [data-testid="stApp"], [data-testid="stMarkdownContainer"], button, input, textarea,
[data-testid="stWidgetLabel"] {{ font-family: 'Bricolage Grotesque', system-ui, sans-serif; }}
[data-testid="stApp"] {{ background: var(--paper); color: var(--ink); }}
[data-testid="stHeader"] {{ background: transparent; }}
[data-testid="stMainBlockContainer"], .block-container {{ max-width: 1240px; padding-top: 2rem; }}
h1 {{ font-weight: 800; font-size: 2.6rem; letter-spacing: -0.03em; line-height: 1.05; color: var(--ink); }}
h2 {{ font-weight: 750; font-size: 1.45rem; letter-spacing: -0.015em; margin-top: 1.3rem; color: var(--ink); }}
h3 {{ font-weight: 700; font-size: 1.1rem; color: var(--ink); }}
p, li {{ line-height: 1.5; }}
#MainMenu, footer {{ visibility: hidden; }}
.lede {{ font-size: 1.15rem; color: var(--muted); max-width: 60ch; }}
.muted {{ color: var(--muted); font-size: .92rem; }}
.pass {{ color: #2C7A3F; font-weight: 600; }}
.fail {{ color: #C23A2C; font-weight: 600; }}

/* sidebar */
[data-testid="stSidebar"] [role="radiogroup"] label {{ padding: .3rem .55rem; border-radius: 10px;
  border: 2px solid transparent; margin-bottom: 2px; }}
[data-testid="stSidebar"] [role="radiogroup"] label p {{ font-size: 1.02rem; font-weight: 600; }}
[data-testid="stSidebar"] [role="radiogroup"] label:has(input:checked) {{ background: var(--lime);
  border-color: var(--ink); box-shadow: 2px 2px 0 var(--ink); }}
.brand {{ margin-bottom: .8rem; }}
[data-testid="stSidebar"] {{ background: #FFFFFF; border-right: 2px solid var(--ink); }}
.brand {{ font-weight: 800; font-size: 1.35rem; letter-spacing: -0.02em; line-height: 1.1; }}
.brand i {{ font-style: normal; background: var(--lime); padding: 0 .25rem; border-radius: 6px; }}

/* buttons: ink outline, hard shadow, they press in when clicked */
[data-testid="stBaseButton-secondary"], [data-testid="stBaseButton-primary"] {{
  border: 2px solid var(--ink) !important; border-radius: 12px !important;
  box-shadow: 3px 3px 0 var(--ink); font-weight: 650; color: var(--ink) !important;
  background: #FFFFFF !important; transition: transform .08s, box-shadow .08s; }}
[data-testid="stBaseButton-primary"] {{ background: var(--lilac) !important; }}
[data-testid="stBaseButton-secondary"]:hover, [data-testid="stBaseButton-primary"]:hover {{
  transform: translate(-1px, -1px); box-shadow: 4px 4px 0 var(--ink); }}
[data-testid="stBaseButton-secondary"]:active, [data-testid="stBaseButton-primary"]:active {{
  transform: translate(3px, 3px); box-shadow: 0 0 0 var(--ink); }}
button:focus-visible {{ outline: 3px solid var(--sky) !important; outline-offset: 2px; }}
@media (prefers-reduced-motion: reduce) {{ * {{ transition: none !important; }} }}

/* segmented controls become pill rows */
[data-testid="stButtonGroup"] button {{ border: 2px solid var(--ink) !important; border-radius: 999px !important;
  margin-right: 6px; font-weight: 600; background: #FFFFFF; color: var(--ink); }}
[data-testid="stButtonGroup"] button[aria-checked="true"] {{ background: var(--ink) !important;
  color: #FFFFFF !important; box-shadow: 3px 3px 0 var(--lilac); }}
[data-testid="stButtonGroup"] button[aria-checked="true"] * {{ color: #FFFFFF !important; }}
[data-testid="stButtonGroup"] button:hover {{ background: var(--butter); }}

[data-testid="stExpander"] details {{ border: 2px solid var(--ink); border-radius: 14px; background: #FFFFFF; }}
[data-testid="stDataFrame"] {{ border: 2px solid var(--ink); border-radius: 12px; overflow: hidden; }}

/* folders: the project hub */
.folder {{ position: relative; margin-top: 24px; background: var(--c); border: 2px solid var(--ink);
  border-radius: 0 18px 18px 18px; box-shadow: 6px 6px 0 var(--ink); padding: 1.1rem 1.2rem 1rem;
  min-height: 300px; }}
.folder::before {{ content: attr(data-tab); position: absolute; top: -26px; left: -2px; height: 26px;
  padding: 0 14px; display: flex; align-items: center; font-size: .82rem; font-weight: 700;
  background: var(--c); border: 2px solid var(--ink); border-bottom: none; border-radius: 12px 12px 0 0; }}
.folder h3 {{ font-size: 1.55rem; font-weight: 800; letter-spacing: -0.02em; margin: 0 0 .25rem; padding: 0; }}
.folder .blurb {{ color: var(--ink); opacity: .78; font-size: .95rem; margin-bottom: .7rem; }}
.papers {{ display: flex; gap: 0; margin: .5rem 0 .9rem; height: 112px; padding-left: 4px; }}
.papers img {{ height: 104px; width: 30%; flex: 0 0 30%; object-fit: cover; border: 2px solid var(--ink);
  border-radius: 8px; background: #fff; margin-right: -22px; box-shadow: 2px 2px 0 var(--ink); }}
.papers img:nth-child(1) {{ transform: rotate(-5deg); }}
.papers img:nth-child(2) {{ transform: rotate(3deg) translateY(4px); }}
.papers img:nth-child(3) {{ transform: rotate(-2deg); }}
.papers img:nth-child(4) {{ transform: rotate(5deg) translateY(2px); }}
.stats {{ display: flex; flex-wrap: wrap; gap: 6px; }}

/* chips and stickers */
.chip {{ display: inline-block; padding: 2px 10px; border: 2px solid var(--ink); border-radius: 999px;
  font-size: .82rem; font-weight: 600; background: #FFFFFF; margin: 0 4px 4px 0; white-space: nowrap;
  font-variant-numeric: tabular-nums; color: var(--ink); }}
.chip.ok {{ background: var(--lime); }} .chip.bad {{ background: var(--coral); }}
.chip.lilac {{ background: var(--lilac); }} .chip.butter {{ background: var(--butter); }}
.chip.sky {{ background: var(--sky); }} .chip.mint {{ background: var(--mint); }}
.crumb {{ color: var(--muted); font-weight: 600; font-size: .95rem; margin-bottom: .2rem; }}

/* stage cards */
.card {{ background: #FFFFFF; border: 2px solid var(--ink); border-radius: 16px; padding: 1rem 1.1rem;
  margin-bottom: .8rem; }}
.card.tint {{ background: var(--c); }}
.card h4 {{ margin: 0 0 .3rem; font-size: 1.05rem; font-weight: 750; }}
.bigquote {{ font-size: 1.35rem; font-weight: 600; line-height: 1.35; letter-spacing: -0.01em;
  border-left: 6px solid var(--lilac); padding: .2rem 0 .2rem 1rem; max-width: 70ch; }}
.quote {{ font-size: .93rem; border-left: 3px solid var(--ink); padding-left: .7rem; margin: .45rem 0;
  color: var(--ink); }}

/* the agent timeline */
.tl {{ display: grid; grid-template-columns: repeat(var(--n), 1fr); gap: 10px; margin: .6rem 0 1rem; }}
.tl .step {{ background: #FFFFFF; border: 2px solid var(--ink); border-radius: 14px; padding: .65rem .75rem; }}
.tl .step b {{ display: block; font-size: 1rem; }}
.tl .step span {{ font-size: .82rem; color: var(--muted); font-variant-numeric: tabular-nums; }}
.tl .step.done {{ background: var(--mint); }}
@media (max-width: 800px) {{ .tl {{ grid-template-columns: 1fr 1fr; }} }}

/* inspector: question cards and the verification receipt */
.qa {{ background: #FFFFFF; border: 2px solid var(--ink); border-radius: 16px; padding: .6rem .9rem;
  margin-bottom: .5rem; }}
.qa .q {{ font-size: 1rem; font-weight: 600; margin: .15rem 0 .35rem; line-height: 1.35; }}
.qa .a {{ display: inline-block; background: var(--lime); border: 2px solid var(--ink); border-radius: 10px;
  padding: 1px 10px; font-weight: 800; font-size: 1.15rem; font-variant-numeric: tabular-nums; }}
.qa .tol {{ color: var(--muted); font-size: .86rem; margin-left: .45rem; }}
.qa .m {{ margin-top: .45rem; font-size: .9rem; }}
.receipt {{ background: #FFFFFF; border: 2px dashed var(--ink); border-radius: 6px; padding: .9rem 1rem;
  font-variant-numeric: tabular-nums; }}
.receipt .hd {{ font-weight: 800; font-size: 1.05rem; margin-bottom: .2rem; }}
.receipt .row {{ display: grid; grid-template-columns: 26px 1fr; gap: 6px; padding: .4rem 0;
  border-bottom: 1px dotted #B8B6D6; }}
.receipt .row:last-child {{ border-bottom: none; }}
.receipt .tick {{ width: 22px; height: 22px; border-radius: 50%; border: 2px solid var(--ink);
  display: flex; align-items: center; justify-content: center; font-size: .75rem; font-weight: 800;
  background: var(--lime); }}
.receipt .tick.x {{ background: var(--coral); }}
.receipt .t {{ font-weight: 650; font-size: .93rem; }}
.receipt .d {{ color: var(--muted); font-size: .84rem; }}
.receipt .sec {{ margin-top: .6rem; font-weight: 700; font-size: .86rem; color: var(--muted); }}
.chain {{ display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }}
.chain figure {{ margin: 0; text-align: center; }}
.chain img {{ height: 92px; border: 2px solid var(--ink); border-radius: 8px; background: #fff; }}
.chain figcaption {{ font-size: .76rem; color: var(--muted); margin-top: 2px; }}
.chain .arrow {{ font-weight: 800; font-size: 1.2rem; }}
.st-key-hero img, .st-key-insp img {{ border: 2px solid var(--ink); border-radius: 14px; }}
/* home and build pages */
.facts {{ display: grid; grid-template-columns: repeat(4, auto); justify-content: start; column-gap: 1.1rem;
  row-gap: .8rem; margin: 1.2rem 0 1.4rem; }}
@media (max-width: 700px) {{ .facts {{ grid-template-columns: repeat(2, auto); }} }}
.facts div {{ background: #FFFFFF; border: 2px solid var(--ink); border-radius: 14px; padding: .55rem .9rem;
  box-shadow: 3px 3px 0 var(--ink); font-variant-numeric: tabular-nums; }}
.facts div:nth-child(1) {{ background: var(--butter); }} .facts div:nth-child(2) {{ background: var(--lime); }}
.facts div:nth-child(3) {{ background: var(--sky); }} .facts div:nth-child(4) {{ background: var(--lilac); }}
.facts b {{ font-size: 1.7rem; font-weight: 800; display: block; line-height: 1.1; }}
.facts span {{ font-size: .85rem; font-weight: 600; }}
.pkg {{ background: #FFFFFF; border: 2px solid var(--ink); border-radius: 16px; padding: .9rem 1.1rem; }}
.pkg dt {{ color: var(--muted); font-size: .85rem; margin-top: .5rem; font-weight: 600; }}
.pkg dd {{ margin: 0; font-variant-numeric: tabular-nums; }}
.gen {{ background: #FFFFFF; border: 2px solid var(--ink); border-left: 8px solid var(--lilac);
  border-radius: 12px; padding: .75rem 1rem; margin-bottom: .6rem; }}
.gen.req {{ border-left-color: var(--butter); }}
.scale {{ position: relative; margin: .4rem 0 1.6rem; padding-top: 16px; }}
.scale .track {{ position: absolute; left: 0; right: 0; top: 16px; height: 9px; border-top: 2px solid var(--ink);
  background: repeating-linear-gradient(90deg, #A9A7C9 0 1px, transparent 1px 14px); }}
.scale .row {{ display: flex; }}
.scale .st {{ flex: 1; text-align: center; }}
.scale .tick {{ width: 4px; height: 20px; background: var(--ink); margin: 0 auto; border-radius: 2px; }}
.scale .st.done .tick {{ background: #2C7A3F; }}
.scale .lab {{ font-size: .86rem; color: var(--muted); margin-top: .35rem; padding: 0 .25rem; }}
.scale .st.now .lab {{ color: var(--ink); font-weight: 750; }}
.scale .st.done .lab {{ color: #2C7A3F; }}
.scale .needle {{ position: absolute; top: 0; width: 0; height: 0; border-left: 8px solid transparent;
  border-right: 8px solid transparent; border-top: 14px solid var(--coral); transition: left .35s ease; }}
.meter {{ height: 12px; background: #E3E2F3; border: 2px solid var(--ink); border-radius: 999px; overflow: hidden; }}
.meter i {{ display: block; height: 100%; background: var(--c, var(--lilac)); }}
</style>
"""


def apply() -> None:
    st.markdown(CSS, unsafe_allow_html=True)


def esc(s) -> str:
    return html.escape(str(s))


def chip(text, kind: str = "") -> str:
    return f'<span class="chip {kind}">{esc(text)}</span>'


@st.cache_data(show_spinner=False, max_entries=600)
def thumb(path: str, h: int = 200) -> str:
    """Small JPEG of an image as a data URI, for HTML pieces (folders, chains)."""
    from PIL import Image
    p = Path(path)
    if not p.exists():
        return ""
    im = Image.open(p).convert("RGB")
    im.thumbnail((int(h * im.width / im.height) + 1, h))
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=82)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


def meter(frac: float | None, colour: str = LILAC) -> str:
    if frac is None:
        return ""
    return f'<div class="meter" style="--c:{colour}"><i style="width:{max(0, min(1, frac)) * 100:.0f}%"></i></div>'
