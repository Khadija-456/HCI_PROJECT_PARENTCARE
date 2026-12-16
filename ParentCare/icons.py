"""Image icons for Parent Care Companion.

Put PNG files in assets/icons/ using the names below. If a file is missing, a simple
built-in drawing is used instead, so the app never breaks. To change an icon later,
just replace the PNG with the same file name.
"""
import base64, io
from functools import lru_cache
from pathlib import Path
from PIL import Image

ICON_DIR = Path(__file__).parent / "assets" / "icons"

_SVG = {
    "check": '<circle cx="32" cy="32" r="28" fill="#10B981"/><path d="M19 33l9 9 18-20" fill="none" stroke="#fff" stroke-width="7" stroke-linecap="round" stroke-linejoin="round"/>',
    "warning": '<path d="M32 6L60 55H4z" fill="#F59E0B" stroke="#F59E0B" stroke-width="4" stroke-linejoin="round"/><path d="M32 22v17" stroke="#fff" stroke-width="6" stroke-linecap="round"/><circle cx="32" cy="47" r="3.6" fill="#fff"/>',
    "link": '<g fill="none" stroke="#0284C7" stroke-width="7" stroke-linecap="round"><path d="M27 37a10 10 0 0 0 14 0l9-9a10 10 0 0 0-14-14l-4 4"/><path d="M37 27a10 10 0 0 0-14 0l-9 9a10 10 0 0 0 14 14l4-4"/></g>',
    "mic": '<rect x="23" y="6" width="18" height="33" rx="9" fill="#10B981"/><path d="M14 30a18 18 0 0 0 36 0M32 48v10M22 58h20" fill="none" stroke="#047857" stroke-width="5" stroke-linecap="round"/>',
    "phone_missed": '<path d="M20 12h-6a4 4 0 0 0-4 4c0 21 17 38 38 38a4 4 0 0 0 4-4v-7l-10-4-5 5c-7-3-13-9-16-16l5-5z" fill="#E11D48"/>',
    "sun": '<circle cx="32" cy="32" r="12" fill="#F59E0B"/><g stroke="#F59E0B" stroke-width="5" stroke-linecap="round"><path d="M32 6v7M32 51v7M6 32h7M51 32h7M14 14l5 5M45 45l5 5M50 14l-5 5M19 45l-5 5"/></g>',
    "sunrise": '<path d="M16 42a16 16 0 0 1 32 0z" fill="#F59E0B"/><g stroke="#F59E0B" stroke-width="5" stroke-linecap="round"><path d="M32 12v7M12 24l5 5M52 24l-5 5M6 42h6M52 42h6"/></g><path d="M10 50h44" stroke="#B45309" stroke-width="5" stroke-linecap="round"/>',
    "sunset": '<path d="M16 42a16 16 0 0 1 32 0z" fill="#F43F5E"/><g stroke="#F43F5E" stroke-width="5" stroke-linecap="round"><path d="M12 24l5 5M52 24l-5 5M6 42h6M52 42h6"/></g><path d="M10 50h44" stroke="#9F1239" stroke-width="5" stroke-linecap="round"/>',
}


@lru_cache(maxsize=None)
def _uri(name: str, src_px: int) -> str:
    path = ICON_DIR / f"{name}.png"
    if path.exists():
        im = Image.open(path).convert("RGBA")
        if max(im.size) > src_px:
            im.thumbnail((src_px, src_px), Image.LANCZOS)
        buf = io.BytesIO(); im.save(buf, "PNG", optimize=True)
        return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()
    svg = _SVG.get(name)
    if svg is None:
        return ""
    full = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">{svg}</svg>'
    return "data:image/svg+xml;base64," + base64.b64encode(full.encode()).decode()


def ico(name: str, px: int = 48, inline: bool = False) -> str:
    """HTML <img> for an icon. px is the display size (used to pick a sharp source size)."""
    uri = _uri(name, px * 2)
    if not uri:
        return ""
    style = f' style="width:{px}px;height:{px}px;display:inline-block;vertical-align:middle;margin-right:8px"' if inline else ""
    return f'<img class="pi" src="{uri}" alt=""{style}>'


def page_icon():
    p = ICON_DIR / "logo.png"
    return Image.open(p) if p.exists() else None


def icon_css() -> str:
    tiles = {"take_": "pill", "unwell": "unwell", "help": "bell", "good": "good"}   # "take_" = every "I took <medicine>" button
    tile_rules = "".join(
        f'[class*="st-key-tile_{k}"] button p:before{{background-image:url("{_uri(v, 112)}");}}' for k, v in tiles.items())
    logo = _uri("logo", 160)
    return f"""<style>
.pi{{ width:100%; height:100%; object-fit:contain; display:block; }}
.brand-mark{{ padding:4px; background:#fff !important; }}
.role-img{{ width:150px; height:150px; margin:0 auto 6px; }}
.role-img.sm{{ width:96px; height:96px; margin-bottom:12px; }}
.kpi-ico{{ background:#fff !important; border:1px solid rgba(16,185,129,.18); padding:8px; box-shadow:0 6px 14px rgba(0,0,0,.08) !important; }}
.row-ico{{ padding:8px; }}
.status .s-ico{{ background:rgba(255,255,255,.92) !important; padding:10px; }}
.parent-hero:after{{ content:"" !important; width:130px; height:130px; right:18px; bottom:-14px; font-size:0 !important; opacity:.2 !important; background:url("{logo}") center/contain no-repeat; }}
[class*="st-key-tile_"] button p:before{{ content:""; display:inline-block; width:56px; height:56px; vertical-align:middle; margin-right:16px; border-radius:16px; background-color:rgba(255,255,255,.94); background-repeat:no-repeat; background-position:center; background-size:78%; box-shadow:0 4px 10px rgba(0,0,0,.16); }}
{tile_rules}
</style>"""
