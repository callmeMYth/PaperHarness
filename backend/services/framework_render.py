"""High-Density Asymmetric Scientific Framework Renderer & 1:1 Native Editable PPTX Engine (V3).

Guarantees:
1. Full-rectangle exterior footprint with genuinely asymmetric, content-weighted interior mosaic
   (zero notches, zero dead whitespace, uniform gutters, closed fine-dashed region frames).
2. 3-Layer hierarchy: Region (Stage / Task) -> Sub-Panel (1.1, 1.2...) -> 12 Heterogeneous DL/SCI Blocks.
3. 100% Native Editable PowerPoint (.pptx):
   - Shapes, dashed frames, pastel ribbons, 3D isometric tensors, matrices, graphs, flow chains -> Native PPTX Shapes
   - LaTeX equations -> Native Editable PowerPoint OMML (<a14:m><m:oMath>) via `latex_to_omml`
   - Mini charts -> Native Editable PowerPoint Charts (`add_chart`)
   - Mini tables -> Native Editable PowerPoint Tables (`add_table`)
   - Single-cell illustrations -> Embedded workspace figures or AI-generated PNG tiles
4. Single Source of Truth: Backend computes exact pixel geometry (`x, y, w, h`) + vector SVG preview
   (with matplotlib Computer Modern math paths), guaranteeing 1:1 fidelity across Canvas, SVG, PDF, PNG, and PPTX.
"""
from __future__ import annotations

import base64
import copy
import html
import io
import math
import os
import re
from functools import lru_cache
from typing import Any

import matplotlib
matplotlib.use("Agg")
from matplotlib.figure import Figure
import pymupdf
from PIL import Image, ImageFont
from pptx import Presentation
from pptx.chart.data import CategoryChartData, XyChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE, XL_LEGEND_POSITION, XL_MARKER_STYLE
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Inches, Pt

from backend.services.latex_to_omml import (
    append_pptx_rich_text_with_math,
    latex_to_pptx_omml,
    latex_to_unicode,
    render_inline_math_svg_tspans,
)

# ---------- Unified 6 Top-Venue Themes ----------
FRAMEWORK_THEMES: dict[str, dict[str, Any]] = {
    "SCI Pastel Mosaic": {
        "bg": "#FFFFFF",
        "ink": "#1E293B",
        "muted": "#475569",
        "arrow": "#2C3545",
        "region_border": "#2C3545",
        "region_bg": "#FFFFFF",
        "badge_bg": "#E06D67",
        "badge_fg": "#FFFFFF",
        "ribbon_bg": "#FCEAE8",
        "ribbon_fg": "#3B2428",
        "banner_bg": "#3A5472",
        "banner_fg": "#FFFFFF",
        "check_color": "#16A34A",
        "panel_border": "#CBD5E1",
        "tones": {
            "blue":     ("#DCEBF7", "#8AB4D8", "#163A5F", "#F4F9FD"),
            "mint":     ("#D9F1E4", "#84CAA4", "#144B30", "#F3FBF7"),
            "lavender": ("#EAE3FA", "#B4A0E5", "#3B296E", "#F8F5FE"),
            "peach":    ("#FCE8D5", "#E5AF7E", "#7A3A12", "#FFF9F3"),
            "rose":     ("#FADEE4", "#E29AA9", "#6E2133", "#FFF5F7"),
            "neutral":  ("#EEF2F6", "#B8C4D0", "#334155", "#F8FAFC"),
            "primary":  ("#DCEBF7", "#8AB4D8", "#163A5F", "#F4F9FD"),
            "accent":   ("#FCE8D5", "#E5AF7E", "#7A3A12", "#FFF9F3"),
            "sage":     ("#D9F1E4", "#84CAA4", "#144B30", "#F3FBF7"),
            "violet":   ("#EAE3FA", "#B4A0E5", "#3B296E", "#F8F5FE"),
        },
        "chart_colors": ["#2563EB", "#DC2626", "#16A34A", "#7C3AED", "#D97706"],
    },
    "CVPR Clean Slate": {
        "bg": "#FFFFFF",
        "ink": "#16191F",
        "muted": "#525A66",
        "arrow": "#2C3B4E",
        "region_border": "#3A506B",
        "region_bg": "#FFFFFF",
        "badge_bg": "#1E3A5F",
        "badge_fg": "#FFFFFF",
        "ribbon_bg": "#E8F0F8",
        "ribbon_fg": "#162C46",
        "banner_bg": "#1E3A5F",
        "banner_fg": "#FFFFFF",
        "check_color": "#1F6F4A",
        "panel_border": "#C5D2E0",
        "tones": {
            "blue":     ("#E3EEF8", "#7BA0C7", "#1E3A5F", "#F5F9FD"),
            "mint":     ("#E3F4EB", "#79BA99", "#14532D", "#F4FBF7"),
            "lavender": ("#EFEAFA", "#A996D9", "#3F3364", "#F9F7FE"),
            "peach":    ("#FDEEE6", "#DF9674", "#9A3412", "#FFF8F4"),
            "rose":     ("#FBE4E7", "#DF939E", "#7F1D2E", "#FFF6F7"),
            "neutral":  ("#F1F3F6", "#BDC5CF", "#2B303A", "#F8F9FB"),
            "primary":  ("#E3EEF8", "#7BA0C7", "#1E3A5F", "#F5F9FD"),
            "accent":   ("#FDEEE6", "#DF9674", "#9A3412", "#FFF8F4"),
            "sage":     ("#E3F4EB", "#79BA99", "#14532D", "#F4FBF7"),
            "violet":   ("#EFEAFA", "#A996D9", "#3F3364", "#F9F7FE"),
        },
        "chart_colors": ["#1E3A5F", "#C2410C", "#1F6F4A", "#5B4B8A", "#0284C7"],
    },
    "NeurIPS Editorial": {
        "bg": "#FFFFFF",
        "ink": "#18181B",
        "muted": "#52525B",
        "arrow": "#3F3F46",
        "region_border": "#4338CA",
        "region_bg": "#FFFFFF",
        "badge_bg": "#4338CA",
        "badge_fg": "#FFFFFF",
        "ribbon_bg": "#EEF2FF",
        "ribbon_fg": "#2E256E",
        "banner_bg": "#312E81",
        "banner_fg": "#FFFFFF",
        "check_color": "#137333",
        "panel_border": "#D4D4DC",
        "tones": {
            "blue":     ("#E8EDFF", "#8B9CE8", "#312E81", "#F6F8FF"),
            "mint":     ("#E4F5E9", "#7DC495", "#0D5224", "#F4FBF6"),
            "lavender": ("#F3E8FF", "#BA94E8", "#581C87", "#FAF6FF"),
            "peach":    ("#FEF0D2", "#E2B264", "#92400E", "#FFFBF1"),
            "rose":     ("#FDE2E8", "#E494A6", "#881337", "#FFF6F8"),
            "neutral":  ("#F4F4F5", "#C4C4CC", "#27272A", "#FAFAFA"),
            "primary":  ("#E8EDFF", "#8B9CE8", "#312E81", "#F6F8FF"),
            "accent":   ("#FEF0D2", "#E2B264", "#92400E", "#FFFBF1"),
            "sage":     ("#E4F5E9", "#7DC495", "#0D5224", "#F4FBF6"),
            "violet":   ("#F3E8FF", "#BA94E8", "#581C87", "#FAF6FF"),
        },
        "chart_colors": ["#4338CA", "#B45309", "#137333", "#7E22CE", "#BE123C"],
    },
    "Nature Scientific": {
        "bg": "#FFFFFF",
        "ink": "#111827",
        "muted": "#4B5563",
        "arrow": "#374151",
        "region_border": "#0369A1",
        "region_bg": "#FFFFFF",
        "badge_bg": "#0369A1",
        "badge_fg": "#FFFFFF",
        "ribbon_bg": "#E0F2FE",
        "ribbon_fg": "#0C4A6E",
        "banner_bg": "#0C4A6E",
        "banner_fg": "#FFFFFF",
        "check_color": "#0F766E",
        "panel_border": "#CBD5E1",
        "tones": {
            "blue":     ("#DEF2FE", "#7ABCE0", "#0C4A6E", "#F3FAFF"),
            "mint":     ("#D2F7F0", "#6BC5B8", "#115E59", "#F1FCFA"),
            "lavender": ("#EDE9FE", "#AA9CE8", "#4C1D95", "#F7F5FF"),
            "peach":    ("#FDE6D8", "#E4A07B", "#9A3412", "#FFF8F4"),
            "rose":     ("#FEE2E2", "#E5989B", "#7F1D1D", "#FFF6F6"),
            "neutral":  ("#F1F5F9", "#B8C5D4", "#1E293B", "#F8FAFC"),
            "primary":  ("#DEF2FE", "#7ABCE0", "#0C4A6E", "#F3FAFF"),
            "accent":   ("#FEE2E2", "#E5989B", "#7F1D1D", "#FFF6F6"),
            "sage":     ("#D2F7F0", "#6BC5B8", "#115E59", "#F1FCFA"),
            "violet":   ("#EDE9FE", "#AA9CE8", "#4C1D95", "#F7F5FF"),
        },
        "chart_colors": ["#0369A1", "#B91C1C", "#0F766E", "#6D28D9", "#D97706"],
    },
    "IEEE Classic": {
        "bg": "#FFFFFF",
        "ink": "#0F172A",
        "muted": "#475569",
        "arrow": "#1E293B",
        "region_border": "#1D4ED8",
        "region_bg": "#FFFFFF",
        "badge_bg": "#1D4ED8",
        "badge_fg": "#FFFFFF",
        "ribbon_bg": "#DBEAFE",
        "ribbon_fg": "#1E3A8A",
        "banner_bg": "#1E3A8A",
        "banner_fg": "#FFFFFF",
        "check_color": "#15803D",
        "panel_border": "#BFCDD9",
        "tones": {
            "blue":     ("#DBEAFE", "#84AEE8", "#1E3A8A", "#F3F8FF"),
            "mint":     ("#DCFCE7", "#84CC9C", "#14532D", "#F3FDF6"),
            "lavender": ("#E8E6FD", "#A69FE6", "#3730A3", "#F7F6FF"),
            "peach":    ("#FEF3C7", "#DFB55B", "#78350F", "#FFFDF2"),
            "rose":     ("#FCE7F3", "#DF96BD", "#831843", "#FFF6FB"),
            "neutral":  ("#F1F5F9", "#B6C2CF", "#1E293B", "#F8FAFC"),
            "primary":  ("#DBEAFE", "#84AEE8", "#1E3A8A", "#F3F8FF"),
            "accent":   ("#FEF3C7", "#DFB55B", "#78350F", "#FFFDF2"),
            "sage":     ("#DCFCE7", "#84CC9C", "#14532D", "#F3FDF6"),
            "violet":   ("#E8E6FD", "#A69FE6", "#3730A3", "#F7F6FF"),
        },
        "chart_colors": ["#1D4ED8", "#B45309", "#15803D", "#0E7490", "#9333EA"],
    },
    "Minimal Monochrome": {
        "bg": "#FFFFFF",
        "ink": "#18181B",
        "muted": "#52525B",
        "arrow": "#27272A",
        "region_border": "#3F3F46",
        "region_bg": "#FFFFFF",
        "badge_bg": "#27272A",
        "badge_fg": "#FFFFFF",
        "ribbon_bg": "#ECECEE",
        "ribbon_fg": "#18181B",
        "banner_bg": "#27272A",
        "banner_fg": "#FFFFFF",
        "check_color": "#27272A",
        "panel_border": "#D4D4D8",
        "tones": {
            "blue":     ("#EAECEF", "#A1A8B3", "#18181B", "#F8F9FA"),
            "mint":     ("#ECEFED", "#A1AEA5", "#18181B", "#F8FAF9"),
            "lavender": ("#EEECF2", "#ABA3B8", "#18181B", "#F9F8FB"),
            "peach":    ("#F2EEEA", "#B8AEA4", "#18181B", "#FAF8F6"),
            "rose":     ("#F1ECEE", "#B5A5AA", "#18181B", "#FAF8F9"),
            "neutral":  ("#F4F4F5", "#C4C4C9", "#27272A", "#FAFAFB"),
            "primary":  ("#EAECEF", "#A1A8B3", "#18181B", "#F8F9FA"),
            "accent":   ("#F2EEEA", "#B8AEA4", "#18181B", "#FAF8F6"),
            "sage":     ("#ECEFED", "#A1AEA5", "#18181B", "#F8FAF9"),
            "violet":   ("#EEECF2", "#ABA3B8", "#18181B", "#F9F8FB"),
        },
        "chart_colors": ["#18181B", "#52525B", "#71717A", "#3F3F46", "#A1A1AA"],
    },
}


def _hex_to_rgb(h: str) -> tuple[int, int, int]:
    c = (h or "#1E293B").strip().lstrip("#")
    if len(c) != 6:
        return 30, 41, 59
    return int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16)


def _tint(hex_c: str, factor: float = 0.85) -> str:
    r, g, b = _hex_to_rgb(hex_c)
    return f"#{int(round(r + (255 - r) * factor)):02X}{int(round(g + (255 - g) * factor)):02X}{int(round(b + (255 - b) * factor)):02X}"


def _darken(hex_c: str, factor: float = 0.72) -> str:
    r, g, b = _hex_to_rgb(hex_c)
    return f"#{int(r * factor):02X}{int(g * factor):02X}{int(b * factor):02X}"


def resolve_framework_theme(bp: dict[str, Any]) -> dict[str, Any]:
    name = str(bp.get("venue_theme") or "SCI Pastel Mosaic")
    if name == "Nature Crisp":
        name = "Nature Scientific"
    base = copy.deepcopy(FRAMEWORK_THEMES.get(name, FRAMEWORK_THEMES["SCI Pastel Mosaic"]))
    custom = bp.get("custom_colors")
    if isinstance(custom, dict):
        p_hex = str(custom.get("primary") or "").strip()
        a_hex = str(custom.get("accent") or "").strip()
        if re.match(r"^#[0-9A-Fa-f]{6}$", p_hex):
            base["tones"]["blue"] = (_tint(p_hex, 0.84), _tint(p_hex, 0.45), _darken(p_hex, 0.74), _tint(p_hex, 0.94))
            base["tones"]["primary"] = base["tones"]["blue"]
            base["region_border"] = _darken(p_hex, 0.85)
            base["arrow"] = _darken(p_hex, 0.80)
            base["banner_bg"] = _darken(p_hex, 0.85)
        if re.match(r"^#[0-9A-Fa-f]{6}$", a_hex):
            base["badge_bg"] = a_hex
            base["ribbon_bg"] = _tint(a_hex, 0.86)
            base["ribbon_fg"] = _darken(a_hex, 0.45)
            base["tones"]["peach"] = (_tint(a_hex, 0.84), _tint(a_hex, 0.48), _darken(a_hex, 0.70), _tint(a_hex, 0.95))
            base["tones"]["accent"] = base["tones"]["peach"]
    return base


# ---------- Real Font Metrics (Windows Segoe UI / YaHei / DejaVu) ----------
@lru_cache(maxsize=64)
def _load_pil_font(size_px: int, bold: bool = False) -> ImageFont.FreeTypeFont | None:
    win_dir = os.environ.get("WINDIR", r"C:\Windows")
    candidates = (
        [
            os.path.join(win_dir, "Fonts", "msyhbd.ttc"),
            os.path.join(win_dir, "Fonts", "segoeuib.ttf"),
            os.path.join(win_dir, "Fonts", "arialbd.ttf"),
        ]
        if bold
        else [
            os.path.join(win_dir, "Fonts", "msyh.ttc"),
            os.path.join(win_dir, "Fonts", "segoeui.ttf"),
            os.path.join(win_dir, "Fonts", "arial.ttf"),
        ]
    )
    for fp in candidates:
        if os.path.exists(fp):
            try:
                return ImageFont.truetype(fp, max(8, int(round(size_px))))
            except Exception:
                continue
    return None


def measure_text_px(text: str, font_size: float, bold: bool = False) -> float:
    clean = re.sub(r"\$([^$\n]+)\$", lambda m: latex_to_unicode(m.group(1)), text or "")
    clean = clean.replace("**", "")
    fnt = _load_pil_font(max(8, int(round(font_size))), bold=bold)
    if fnt is not None:
        try:
            bbox = fnt.getbbox(clean or " ")
            return float(bbox[2] - bbox[0]) * 1.04
        except Exception:
            pass
    total = 0.0
    for ch in clean:
        if "\u4e00" <= ch <= "\u9fff" or "\u3000" <= ch <= "\u303f" or "\uff00" <= ch <= "\uffef":
            total += 1.02
        elif ch in "MW@#%&":
            total += 0.84
        elif ch.isupper():
            total += 0.67
        elif ch in "ilI1.,|:;!'\" ":
            total += 0.34
        else:
            total += 0.56
    return total * font_size * (1.05 if bold else 1.0)


def wrap_text_real(text: str, max_w: float, font_size: float, bold: bool = False) -> list[str]:
    lim = max(42.0, max_w)
    out: list[str] = []
    for raw in (text or "").split("\n"):
        raw = raw.strip()
        if not raw:
            continue
        if measure_text_px(raw, font_size, bold) <= lim:
            out.append(raw)
            continue
        # Keep $...$ math expressions indivisible when wrapping
        toks: list[str] = []
        parts = re.split(r"(\$[^$\n]+?\$)", raw)
        for pt in parts:
            if not pt:
                continue
            if pt.startswith("$") and pt.endswith("$"):
                toks.append(pt)
                continue
            buf = ""
            for ch in pt:
                if "\u4e00" <= ch <= "\u9fff":
                    if buf:
                        toks.append(buf)
                        buf = ""
                    toks.append(ch)
                elif ch == " ":
                    if buf:
                        toks.append(buf)
                        buf = ""
                    toks.append(" ")
                else:
                    buf += ch
            if buf:
                toks.append(buf)
        cur = ""
        for tok in toks:
            if tok == " " and not cur:
                continue
            if measure_text_px(cur + tok, font_size, bold) <= lim or not cur:
                cur += tok
            else:
                out.append(cur.strip())
                cur = "" if tok == " " else tok
        if cur.strip():
            out.append(cur.strip())
    return out or [""]


# ---------- Shared Pure-SVG Vector Micro-Icons (Zero Front/Back Drift!) ----------
def _icon_svg_inner(kind: str, stroke: str) -> str:
    """24x24 clean academic vector icon paths shared across SVG, PDF, PNG, and 4x raster PPTX."""
    fill_soft = _tint(stroke, 0.78)
    icons: dict[str, str] = {
        "vision": f'<rect x="2.5" y="4.5" width="19" height="15" rx="2.5" fill="{fill_soft}" stroke="{stroke}" stroke-width="1.6"/><circle cx="8.5" cy="9.5" r="2" fill="{stroke}"/><path d="M3.5 17.5 L9.5 12 L14 15.5 L17 13 L20.5 17.5" fill="none" stroke="{stroke}" stroke-width="1.5" stroke-linejoin="round"/>',
        "patch_grid": f'<rect x="3" y="3" width="5" height="5" rx="0.8" fill="{fill_soft}" stroke="{stroke}" stroke-width="1.2"/><rect x="9.5" y="3" width="5" height="5" rx="0.8" fill="{stroke}" fill-opacity="0.35" stroke="{stroke}" stroke-width="1.2"/><rect x="16" y="3" width="5" height="5" rx="0.8" fill="{fill_soft}" stroke="{stroke}" stroke-width="1.2"/><rect x="3" y="9.5" width="5" height="5" rx="0.8" fill="{stroke}" fill-opacity="0.5" stroke="{stroke}" stroke-width="1.2"/><rect x="9.5" y="9.5" width="5" height="5" rx="0.8" fill="{stroke}" fill-opacity="0.8" stroke="{stroke}" stroke-width="1.2"/><rect x="16" y="9.5" width="5" height="5" rx="0.8" fill="{fill_soft}" stroke="{stroke}" stroke-width="1.2"/><rect x="3" y="16" width="5" height="5" rx="0.8" fill="{fill_soft}" stroke="{stroke}" stroke-width="1.2"/><rect x="9.5" y="16" width="5" height="5" rx="0.8" fill="{stroke}" fill-opacity="0.4" stroke="{stroke}" stroke-width="1.2"/><rect x="16" y="16" width="5" height="5" rx="0.8" fill="{stroke}" fill-opacity="0.7" stroke="{stroke}" stroke-width="1.2"/>',
        "text": f'<rect x="3.5" y="3" width="17" height="18" rx="2" fill="{fill_soft}" stroke="{stroke}" stroke-width="1.5"/><path d="M7 8 H17 M7 12 H15 M7 16 H13" stroke="{stroke}" stroke-width="1.6" stroke-linecap="round"/>',
        "audio": f'<path d="M4 12 V12 M7.5 8 V16 M11 5 V19 M14.5 9 V15 M18 7 V17 M21 11 V13" stroke="{stroke}" stroke-width="2" stroke-linecap="round"/>',
        "cube": f'<polygon points="12,3 20,7.5 12,12 4,7.5" fill="{fill_soft}" stroke="{stroke}" stroke-width="1.4" stroke-linejoin="round"/><polygon points="4,7.5 12,12 12,21 4,16.5" fill="{stroke}" fill-opacity="0.28" stroke="{stroke}" stroke-width="1.4" stroke-linejoin="round"/><polygon points="12,12 20,7.5 20,16.5 12,21" fill="{stroke}" fill-opacity="0.14" stroke="{stroke}" stroke-width="1.4" stroke-linejoin="round"/>',
        "layers": f'<polygon points="12,3 21,7.5 12,12 3,7.5" fill="{fill_soft}" stroke="{stroke}" stroke-width="1.5" stroke-linejoin="round"/><path d="M3 12 L12 16.5 L21 12 M3 16.5 L12 21 L21 16.5" fill="none" stroke="{stroke}" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/>',
        "transformer": f'<rect x="4" y="3.5" width="16" height="4.2" rx="1.3" fill="{fill_soft}" stroke="{stroke}" stroke-width="1.3"/><rect x="4" y="10" width="16" height="4.2" rx="1.3" fill="{stroke}" fill-opacity="0.28" stroke="{stroke}" stroke-width="1.3"/><rect x="4" y="16.5" width="16" height="4.2" rx="1.3" fill="{stroke}" fill-opacity="0.52" stroke="{stroke}" stroke-width="1.3"/>',
        "cnn": f'<polygon points="3,6 9,4 9,19 3,21" fill="{fill_soft}" stroke="{stroke}" stroke-width="1.3"/><polygon points="10.5,8 15.5,6.5 15.5,17.5 10.5,19" fill="{stroke}" fill-opacity="0.32" stroke="{stroke}" stroke-width="1.3"/><polygon points="17,10 21,9 21,15 17,16" fill="{stroke}" fill-opacity="0.65" stroke="{stroke}" stroke-width="1.3"/>',
        "attention": f'<circle cx="5.5" cy="6" r="2.2" fill="{fill_soft}" stroke="{stroke}" stroke-width="1.4"/><circle cx="5.5" cy="18" r="2.2" fill="{fill_soft}" stroke="{stroke}" stroke-width="1.4"/><circle cx="18.5" cy="6" r="2.2" fill="{stroke}" fill-opacity="0.6" stroke="{stroke}" stroke-width="1.4"/><circle cx="18.5" cy="18" r="2.2" fill="{stroke}" fill-opacity="0.6" stroke="{stroke}" stroke-width="1.4"/><path d="M7.7 6 L16.3 6 M7.7 18 L16.3 18 M7.5 7.2 L16.5 16.8 M7.5 16.8 L16.5 7.2" stroke="{stroke}" stroke-width="1.2"/>',
        "router": f'<polygon points="7,8 11,12 7,16 3,12" fill="{fill_soft}" stroke="{stroke}" stroke-width="1.4"/><path d="M11 12 L16 6 M11 12 L16 12 M11 12 L16 18" stroke="{stroke}" stroke-width="1.4"/><rect x="16" y="4" width="5" height="4" rx="1" fill="{stroke}" fill-opacity="0.65" stroke="{stroke}" stroke-width="1.2"/><rect x="16" y="10" width="5" height="4" rx="1" fill="{fill_soft}" stroke="{stroke}" stroke-width="1.2"/><rect x="16" y="16" width="5" height="4" rx="1" fill="{stroke}" fill-opacity="0.65" stroke="{stroke}" stroke-width="1.2"/>',
        "loss": f'<path d="M4 5 C7 15, 11 18, 20 18.5" fill="none" stroke="{stroke}" stroke-width="2" stroke-linecap="round"/><path d="M3 19.5 H21 M3.5 4 V19.5" stroke="{stroke}" stroke-width="1.3" stroke-linecap="round"/><circle cx="17.5" cy="18.2" r="2" fill="{stroke}"/>',
        "graph": f'<circle cx="6" cy="7" r="2.3" fill="{fill_soft}" stroke="{stroke}" stroke-width="1.4"/><circle cx="18" cy="6" r="2.3" fill="{stroke}" fill-opacity="0.45" stroke="{stroke}" stroke-width="1.4"/><circle cx="12" cy="18" r="2.3" fill="{fill_soft}" stroke="{stroke}" stroke-width="1.4"/><path d="M8.2 6.8 L15.7 6.2 M7.2 9 L10.8 16 M16.8 8 L13.2 16" stroke="{stroke}" stroke-width="1.3"/>',
        "database": f'<ellipse cx="12" cy="6" rx="7.5" ry="2.8" fill="{fill_soft}" stroke="{stroke}" stroke-width="1.4"/><path d="M4.5 6 V18 C4.5 19.6 7.9 20.8 12 20.8 C16.1 20.8 19.5 19.6 19.5 18 V6" fill="{fill_soft}" fill-opacity="0.45" stroke="{stroke}" stroke-width="1.4"/><path d="M4.5 12 C4.5 13.6 7.9 14.8 12 14.8 C16.1 14.8 19.5 13.6 19.5 12" fill="none" stroke="{stroke}" stroke-width="1.3"/>',
        "filter": f'<polygon points="3.5,4.5 20.5,4.5 14,12.5 14,19 10,20.5 10,12.5" fill="{fill_soft}" stroke="{stroke}" stroke-width="1.5" stroke-linejoin="round"/>',
        "chart": f'<path d="M3.5 19.5 H20.5 M4 4 V19.5" stroke="{stroke}" stroke-width="1.4" stroke-linecap="round"/><rect x="6.5" y="12" width="3" height="7.5" fill="{fill_soft}" stroke="{stroke}" stroke-width="1.2"/><rect x="11" y="8" width="3" height="11.5" fill="{stroke}" fill-opacity="0.4" stroke="{stroke}" stroke-width="1.2"/><rect x="15.5" y="5.5" width="3" height="14" fill="{stroke}" fill-opacity="0.7" stroke="{stroke}" stroke-width="1.2"/>',
        "target": f'<circle cx="12" cy="12" r="8.5" fill="{fill_soft}" stroke="{stroke}" stroke-width="1.4"/><circle cx="12" cy="12" r="4.8" fill="#FFFFFF" stroke="{stroke}" stroke-width="1.4"/><circle cx="12" cy="12" r="1.8" fill="{stroke}"/>',
        "shield": f'<path d="M12 3 L19.5 6 V12 C19.5 16.5 16.2 19.8 12 21 C7.8 19.8 4.5 16.5 4.5 12 V6 Z" fill="{fill_soft}" stroke="{stroke}" stroke-width="1.5" stroke-linejoin="round"/><path d="M8.8 12.2 L11 14.5 L15.5 9.5" fill="none" stroke="{stroke}" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"/>',
        "cpu": f'<rect x="6.5" y="6.5" width="11" height="11" rx="2" fill="{fill_soft}" stroke="{stroke}" stroke-width="1.5"/><rect x="9.5" y="9.5" width="5" height="5" rx="0.8" fill="{stroke}" fill-opacity="0.55"/><path d="M9.5 3.5 V6.5 M14.5 3.5 V6.5 M9.5 17.5 V20.5 M14.5 17.5 V20.5 M3.5 9.5 H6.5 M3.5 14.5 H6.5 M17.5 9.5 H20.5 M17.5 14.5 H20.5" stroke="{stroke}" stroke-width="1.5" stroke-linecap="round"/>',
        "robot": f'<rect x="4.5" y="7" width="15" height="12" rx="3" fill="{fill_soft}" stroke="{stroke}" stroke-width="1.5"/><circle cx="9.5" cy="12.5" r="1.6" fill="{stroke}"/><circle cx="14.5" cy="12.5" r="1.6" fill="{stroke}"/><path d="M12 3.5 V7 M9 16 H15" stroke="{stroke}" stroke-width="1.5" stroke-linecap="round"/>',
        "spark": f'<path d="M12 3 L14.2 9.8 L21 12 L14.2 14.2 L12 21 L9.8 14.2 L3 12 L9.8 9.8 Z" fill="{fill_soft}" stroke="{stroke}" stroke-width="1.5" stroke-linejoin="round"/>',
        "clock": f'<circle cx="12" cy="12" r="8.5" fill="{fill_soft}" stroke="{stroke}" stroke-width="1.5"/><path d="M12 7.2 V12 L15.5 14" fill="none" stroke="{stroke}" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/>',
        "code": f'<path d="M8.5 7.5 L4 12 L8.5 16.5 M15.5 7.5 L20 12 L15.5 16.5 M13.5 5.5 L10.5 18.5" fill="none" stroke="{stroke}" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"/>',
    }
    return icons.get(kind, icons["layers"])


@lru_cache(maxsize=256)
def _icon_png_bytes(kind: str, stroke: str, px: int = 96) -> bytes:
    svg_str = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" width="{px}" height="{px}">{_icon_svg_inner(kind, stroke)}</svg>'
    pdf_bytes = pymupdf.open(stream=svg_str.encode("utf-8"), filetype="svg").convert_to_pdf()
    doc = pymupdf.open(stream=pdf_bytes, filetype="pdf")
    return doc[0].get_pixmap(dpi=192, alpha=True).tobytes("png")


# ---------- LaTeX -> Crisp Vector SVG Math Renderer (for SVG/PDF/PNG preview) ----------
def _sanitize_for_mathtext(tex: str) -> str:
    s = (tex or "").strip()
    if s.startswith("$$") and s.endswith("$$"):
        s = s[2:-2].strip()
    elif s.startswith("$") and s.endswith("$"):
        s = s[1:-1].strip()
    s = re.sub(r"\\label\{[^}]*\}|\\tag\{[^}]*\}", "", s)
    s = re.sub(r"\\text\{([^}]*)\}", r"\\mathrm{\1}", s)
    s = re.sub(r"\\textrm\{([^}]*)\}", r"\\mathrm{\1}", s)
    s = re.sub(r"\\operatorname\{([^}]*)\}", r"\\mathrm{\1}", s)
    s = re.sub(r"\\bm\{([^}]*)\}", r"\\mathbf{\1}", s)
    s = re.sub(r"\\boldsymbol\{([^}]*)\}", r"\\mathbf{\1}", s)
    s = s.replace(r"\triangleq", "=").replace(r"\coloneqq", "=").replace(r"\argmin", r"\arg\min").replace(r"\argmax", r"\arg\max")
    s = s.replace(r"\top", r"\mathsf{T}").replace(r"\lVert", r"\|").replace(r"\rVert", r"\|").replace(r"\Vert", r"\|")
    s = s.replace(r"\leqslant", r"\leq").replace(r"\geqslant", r"\geq").replace(r"\dfrac", r"\frac").replace(r"\tfrac", r"\frac")
    return s


@lru_cache(maxsize=256)
def _render_latex_math_png_b64(latex: str, font_pt: float, color_hex: str) -> tuple[str, float, float] | None:
    """Render LaTeX math with matplotlib STIX publication fonts into crisp transparent 240-DPI PNG + (w, h) px."""
    raw = (latex or "").strip()
    if not raw:
        return None
    has_brace = bool(re.search(r"\\begin\{cases\}", raw))
    cleaned = re.sub(r"\\begin\{(aligned|align|gather|cases|equation)\*?\}", "", raw)
    cleaned = re.sub(r"\\end\{(aligned|align|gather|cases|equation)\*?\}", "", cleaned)
    rows = [r.strip().replace("&", r"\;\;") for r in re.split(r"\\\\", cleaned) if r.strip()]
    if not rows:
        return None

    try:
        fig = Figure(figsize=(6.4, max(0.55, 0.44 * len(rows))), dpi=240)
        fig.patch.set_alpha(0.0)
        rc = {"mathtext.fontset": "stix", "font.family": "STIXGeneral"}
        with matplotlib.rc_context(rc):
            y_step = 1.0 / max(1, len(rows))
            for ri, row in enumerate(rows):
                line_tex = _sanitize_for_mathtext(row)
                y_pos = 1.0 - (ri + 0.5) * y_step
                fig.text(
                    0.06 if has_brace else 0.5,
                    y_pos,
                    f"${line_tex}$",
                    fontsize=max(9.0, font_pt * 0.96),
                    color=color_hex,
                    ha="left" if has_brace else "center",
                    va="center",
                )
            if has_brace and len(rows) >= 2:
                fig.text(0.02, 0.5, r"$\{$", fontsize=max(16.0, font_pt * (0.95 * len(rows))), color=color_hex, ha="center", va="center")
            buf = io.BytesIO()
            fig.savefig(buf, format="png", dpi=240, transparent=True, bbox_inches="tight", pad_inches=0.04)
        png_bytes = buf.getvalue()
        im = Image.open(io.BytesIO(png_bytes))
        w_px, h_px = im.size
        scale_down = 96.0 / 240.0
        return base64.b64encode(png_bytes).decode("ascii"), w_px * scale_down, h_px * scale_down
    except Exception:
        return None


def _rounded_rect_path(x: float, y: float, w: float, h: float, r: float = 10.0) -> str:
    r = min(r, w / 2.0, h / 2.0)
    return (
        f"M {x + r:.1f} {y:.1f} H {x + w - r:.1f} Q {x + w:.1f} {y:.1f} {x + w:.1f} {y + r:.1f} "
        f"V {y + h - r:.1f} Q {x + w:.1f} {y + h:.1f} {x + w - r:.1f} {y + h:.1f} "
        f"H {x + r:.1f} Q {x:.1f} {y + h:.1f} {x:.1f} {y + h - r:.1f} "
        f"V {y + r:.1f} Q {x:.1f} {y:.1f} {x + r:.1f} {y:.1f} Z"
    )


def _svg_arrowhead(x1: float, y1: float, x2: float, y2: float, color: str, size: float = 6.5) -> str:
    """Explicit SVG triangle arrowhead polygon (100% consistent in browsers AND PyMuPDF PDF/PNG)."""
    dx, dy = x2 - x1, y2 - y1
    dist = math.hypot(dx, dy)
    if dist < 1e-3:
        return ""
    ux, uy = dx / dist, dy / dist
    px, py = -uy, ux
    bx, by = x2 - ux * size, y2 - uy * size
    hw = size * 0.48
    p1 = f"{x2:.1f},{y2:.1f}"
    p2 = f"{bx + px * hw:.1f},{by + py * hw:.1f}"
    p3 = f"{bx - px * hw:.1f},{by - py * hw:.1f}"
    return f'<polygon points="{p1} {p2} {p3}" fill="{color}"/>'


# ---------- Block Height Estimation & Asymmetric Full-Rectangle Mosaic Solver ----------
def _estimate_block_height(blk: dict[str, Any], avail_w: float, base_fs: float) -> float:
    kind = str(blk.get("kind") or "bullet_list")
    w = max(130.0, avail_w)
    fs = base_fs

    if kind == "icon_grid":
        items = blk.get("items") or []
        cols = max(1, min(4, int(blk.get("cols") or (3 if w >= 360 else 2 if w >= 200 else 1))))
        rows = max(1, math.ceil(len(items) / cols))
        return rows * 48.0 + max(0, rows - 1) * 6.0 + 4.0

    if kind == "flow_chain":
        steps = blk.get("steps") or []
        per_row = max(2, min(6, int(w // 86)))
        rows = max(1, math.ceil(len(steps) / per_row))
        return rows * 52.0 + max(0, rows - 1) * 14.0 + 4.0

    if kind == "equation_box":
        raw = str(blk.get("latex") or "")
        n_lines = max(1, len([x for x in re.split(r"\\\\", raw) if x.strip()]))
        title_h = 18.0 if blk.get("title") else 0.0
        return title_h + 18.0 + n_lines * max(32.0, fs * 2.45)

    if kind in ("bullet_list", "checklist"):
        items = blk.get("items") or []
        lh = fs * 1.38
        total = 4.0
        for it in items:
            lines = wrap_text_real(str(it), w - 22.0, fs - 0.5)
            total += max(1, len(lines)) * lh + 3.0
        return max(36.0, total)

    if kind == "metric_cards":
        return 60.0

    if kind == "tensor_arch":
        return 92.0 if blk.get("caption") else 76.0

    if kind == "matrix_grid":
        return 118.0

    if kind == "mini_graph":
        return 118.0

    if kind == "mini_chart":
        return 146.0

    if kind == "table_mini":
        rows = blk.get("rows") or []
        return 26.0 + max(1, len(rows)) * 22.0 + 4.0

    if kind == "illustration":
        return float(blk.get("pref_h") or 124.0)

    return 60.0


def _estimate_panel_need(panel: dict[str, Any], est_w: float, base_fs: float) -> float:
    blocks = panel.get("blocks") or []
    # Wide panels with 2 complementary blocks pack side-by-side horizontally (like style_reference.png!)
    if len(blocks) == 2 and (panel.get("side_by_side") or (est_w >= 460 and any(b.get("kind") in ("equation_box", "mini_chart", "matrix_grid", "mini_graph", "tensor_arch", "table_mini") for b in blocks))):
        h1 = _estimate_block_height(blocks[0], est_w * 0.54 - 12.0, base_fs)
        h2 = _estimate_block_height(blocks[1], est_w * 0.44 - 12.0, base_fs)
        return max(84.0, 32.0 + max(h1, h2) + 12.0)
    h = 30.0 + 10.0  # crisp header ribbon + padding
    for b in blocks:
        h += _estimate_block_height(b, est_w - 16.0, base_fs) + 6.0
    return max(76.0, h)


def _compute_region_rects(
    regions: list[dict[str, Any]],
    x0: float,
    y0: float,
    W: float,
    H: float,
    gutter: float,
    preset: str = "auto",
) -> list[tuple[float, float, float, float]]:
    """Compute flush full-rectangle asymmetric mosaic rectangles for N regions (zero notches, zero equal grids)."""
    n = len(regions)
    if n == 0:
        return []
    weights = [max(0.55, min(2.4, float(r.get("weight") or 1.0))) for r in regions]
    # Boost weight gently by panel/block richness so denser regions naturally get more area
    for i, r in enumerate(regions):
        n_blocks = sum(len(p.get("blocks") or []) for p in (r.get("panels") or []))
        n_panels = max(1, len(r.get("panels") or []))
        weights[i] *= (0.75 + 0.14 * n_panels + 0.08 * n_blocks)

    def clamp_ratio(a: float, b: float, lo: float = 0.30, hi: float = 0.70) -> float:
        r = a / max(1e-4, a + b)
        # Avoid robotic 0.50/0.50 split when weights are very close — give subtle editorial asymmetry!
        if abs(r - 0.50) < 0.035:
            r = 0.44 if a <= b else 0.56
        return max(lo, min(hi, r))

    if n == 1:
        return [(x0, y0, W, H)]

    if n == 2:
        if preset == "stacked":
            rh = clamp_ratio(weights[0], weights[1], 0.34, 0.66)
            h1 = (H - gutter) * rh
            return [(x0, y0, W, h1), (x0, y0 + h1 + gutter, W, H - gutter - h1)]
        rw = clamp_ratio(weights[0], weights[1], 0.33, 0.67)
        w1 = (W - gutter) * rw
        return [(x0, y0, w1, H), (x0 + w1 + gutter, y0, W - gutter - w1, H)]

    if n == 3:
        # Choose between: top2_bottom1 | left2_right1 | left1_right2
        eff = preset
        if eff == "auto":
            if weights[0] >= max(weights[1], weights[2]) * 1.18:
                eff = "left1_right2"
            elif weights[2] >= max(weights[0], weights[1]) * 1.05:
                eff = "top2_bottom1"
            else:
                eff = "top2_bottom1"

        if eff == "left1_right2":
            rw = clamp_ratio(weights[0], (weights[1] + weights[2]) * 0.65, 0.30, 0.46)
            w1 = (W - gutter) * rw
            w_r = W - gutter - w1
            rh = clamp_ratio(weights[1], weights[2], 0.36, 0.64)
            h1 = (H - gutter) * rh
            return [
                (x0, y0, w1, H),
                (x0 + w1 + gutter, y0, w_r, h1),
                (x0 + w1 + gutter, y0 + h1 + gutter, w_r, H - gutter - h1),
            ]
        if eff == "left2_right1":
            rw = clamp_ratio((weights[0] + weights[1]) * 0.65, weights[2], 0.38, 0.54)
            w_l = (W - gutter) * rw
            w_r = W - gutter - w_l
            rh = clamp_ratio(weights[0], weights[1], 0.36, 0.64)
            h1 = (H - gutter) * rh
            return [
                (x0, y0, w_l, h1),
                (x0, y0 + h1 + gutter, w_l, H - gutter - h1),
                (x0 + w_l + gutter, y0, w_r, H),
            ]
        # Default top2_bottom1 (signature asymmetric 3-region mosaic!)
        rh = clamp_ratio(max(weights[0], weights[1]), weights[2] * 1.08, 0.40, 0.56)
        h_top = (H - gutter) * rh
        h_bot = H - gutter - h_top
        rw_top = clamp_ratio(weights[0], weights[1], 0.35, 0.65)
        w1 = (W - gutter) * rw_top
        return [
            (x0, y0, w1, h_top),
            (x0 + w1 + gutter, y0, W - gutter - w1, h_top),
            (x0, y0 + h_top + gutter, W, h_bot),
        ]

    if n == 4:
        eff = preset
        if eff == "auto":
            if weights[0] >= max(weights[1:]) * 1.25:
                eff = "left1_right3"
            elif weights[3] >= max(weights[:3]) * 1.25:
                eff = "top3_bottom1"
            else:
                eff = "offset_2x2"

        if eff == "left1_right3":
            rw = clamp_ratio(weights[0], sum(weights[1:]) * 0.48, 0.27, 0.38)
            w_l = (W - gutter) * rw
            w_r = W - gutter - w_l
            # Right side: top2_bottom1 or 3 uneven rows
            rh_top = clamp_ratio(max(weights[1], weights[2]), weights[3], 0.42, 0.58)
            h_rt = (H - gutter) * rh_top
            h_rb = H - gutter - h_rt
            rw_rt = clamp_ratio(weights[1], weights[2], 0.38, 0.62)
            w_r1 = (w_r - gutter) * rw_rt
            return [
                (x0, y0, w_l, H),
                (x0 + w_l + gutter, y0, w_r1, h_rt),
                (x0 + w_l + gutter + w_r1 + gutter, y0, w_r - gutter - w_r1, h_rt),
                (x0 + w_l + gutter, y0 + h_rt + gutter, w_r, h_rb),
            ]
        if eff == "top3_bottom1":
            rh = clamp_ratio(max(weights[:3]), weights[3] * 1.1, 0.42, 0.56)
            h_top = (H - gutter) * rh
            h_bot = H - gutter - h_top
            s3 = sum(weights[:3])
            w1 = (W - 2 * gutter) * max(0.24, min(0.42, weights[0] / s3))
            w2 = (W - 2 * gutter) * max(0.24, min(0.42, weights[1] / s3))
            w3 = W - 2 * gutter - w1 - w2
            return [
                (x0, y0, w1, h_top),
                (x0 + w1 + gutter, y0, w2, h_top),
                (x0 + w1 + gutter + w2 + gutter, y0, w3, h_top),
                (x0, y0 + h_top + gutter, W, h_bot),
            ]
        # Default offset_2x2: staggered internal vertical seam (e.g., top 42/58, bottom 57/43)!
        rh = clamp_ratio(weights[0] + weights[1], weights[2] + weights[3], 0.42, 0.58)
        h_top = (H - gutter) * rh
        h_bot = H - gutter - h_top
        rw_t = clamp_ratio(weights[0], weights[1], 0.36, 0.64)
        rw_b = clamp_ratio(weights[2], weights[3], 0.36, 0.64)
        # Enforce staggered seam by at least 11% width so it NEVER looks like a rigid equal 2x2!
        if abs(rw_t - rw_b) < 0.11:
            if rw_t <= 0.5:
                rw_t = min(0.44, rw_t)
                rw_b = max(0.56, rw_b)
            else:
                rw_t = max(0.56, rw_t)
                rw_b = min(0.44, rw_b)
        wt1 = (W - gutter) * rw_t
        wb1 = (W - gutter) * rw_b
        return [
            (x0, y0, wt1, h_top),
            (x0 + wt1 + gutter, y0, W - gutter - wt1, h_top),
            (x0, y0 + h_top + gutter, wb1, h_bot),
            (x0 + wb1 + gutter, y0 + h_top + gutter, W - gutter - wb1, h_bot),
        ]

    # N >= 5: Classic SCI Mosaic (Left full-height Region 1 + Right asymmetric multi-row mosaic!)
    rw_left = clamp_ratio(weights[0], sum(weights[1:]) * 0.35, 0.25, 0.32)
    w_l = (W - gutter) * rw_left
    w_r = W - gutter - w_l
    rest_rects = _compute_region_rects(regions[1:], x0 + w_l + gutter, y0, w_r, H, gutter, preset="auto")
    return [(x0, y0, w_l, H)] + rest_rects


def compute_framework_layout(bp: dict[str, Any]) -> dict[str, Any]:
    """Deterministic asymmetric full-rectangle 3-layer layout solver with tight content-hugged proportions."""
    out = copy.deepcopy(bp)
    out["schema_version"] = "framework_v3"
    out.setdefault("venue_theme", "SCI Pastel Mosaic")
    aspect = str(out.get("aspect") or "4:3")
    regions = list(out.get("regions") or [])
    if not regions:
        return copy.deepcopy(FRAMEWORK_TEMPLATES["multimodal_vlm_mosaic"])

    n_reg = len(regions)
    # Paper-ready `figure*` proportions (~1080px wide -> 13.5-16.5px fonts print crisply at 7-8.5pt in 2-col PDF!)
    W = int(out.get("width") or (1180 if n_reg >= 5 else (1140 if aspect == "16:9" else 1080)))
    base_fs = float(out.get("font_size") or 14.0)
    out["font_size"] = base_fs

    show_banner = bool(out.get("show_title_banner", False))
    show_footer = bool(out.get("show_footer_legend", False))
    PAD = 12.0
    GUTTER = 14.0
    top_y = PAD + (56.0 if show_banner else 0.0)
    bot_h = 46.0 if show_footer else 0.0
    avail_w = W - 2 * PAD

    # Normalize IDs
    for ri, reg in enumerate(regions):
        reg["id"] = str(reg.get("id") or f"r{ri + 1}")
        reg["badge"] = str(reg.get("badge") or f"Stage {ri + 1}")
        reg["title"] = str(reg.get("title") or f"Module {ri + 1}")
        for pi, pan in enumerate(reg.get("panels") or []):
            pan["id"] = str(pan.get("id") or f"{reg['id']}_p{pi + 1}")
            pan["code"] = str(pan.get("code") or f"{ri + 1}.{pi + 1}")
            pan["title"] = str(pan.get("title") or f"Submodule {pi + 1}")
            pan["header_tone"] = str(pan.get("header_tone") or ["blue", "lavender", "mint", "peach"][pi % 4])
            for bi, blk in enumerate(pan.get("blocks") or []):
                blk["id"] = str(blk.get("id") or f"{pan['id']}_b{bi + 1}")

    # Auto-fit TIGHT paper-ready canvas height directly from real content needs (zero empty deserts!)
    preset_str = str(out.get("layout_preset") or "auto")
    probe_h = 680.0
    probe_rects = _compute_region_rects(regions, PAD, top_y, avail_w, probe_h, GUTTER, preset=preset_str)
    req_scale = 0.0
    for reg, (_, _, prw, prh) in zip(regions, probe_rects):
        panels = reg.get("panels") or []
        if not panels:
            continue
        iw = max(200.0, prw - 16.0)
        is_tall = prh > prw * 1.12
        mpr = 1 if (is_tall or iw < 420) else (2 if iw < 740 else 3)
        if all("row" in p and p["row"] is not None for p in panels):
            rmap_p: dict[int, list[dict[str, Any]]] = {}
            for p in panels:
                rmap_p.setdefault(int(p["row"]), []).append(p)
            prows = [rmap_p[k] for k in sorted(rmap_p.keys())]
        else:
            prows = [panels[i : i + mpr] for i in range(0, len(panels), mpr)]
        need_h = 48.0 + sum(max(_estimate_panel_need(p, (iw - 8 * (len(pr) - 1)) / len(pr), base_fs) for p in pr) for pr in prows) + 8.0 * max(0, len(prows) - 1)
        req_scale = max(req_scale, need_h / max(110.0, prh))

    tight_avail_h = max(480.0, min(780.0, probe_h * max(0.70, min(1.12, req_scale * 1.02))))
    H = int(round(top_y + tight_avail_h + PAD + bot_h))
    out["width"], out["height"] = W, H
    avail_h = H - top_y - PAD - bot_h

    rects = _compute_region_rects(
        regions, PAD, top_y, avail_w, avail_h, GUTTER, preset=preset_str
    )

    # Pack Sub-Panels inside each Region cleanly (filling 100% of region interior with tight visual density!)
    for reg, (rx, ry, rw, rh) in zip(regions, rects):
        reg["x"], reg["y"], reg["w"], reg["h"] = round(rx, 1), round(ry, 1), round(rw, 1), round(rh, 1)
        panels = reg.get("panels") or []
        if not panels:
            continue
        inner_x = rx + 9.0
        inner_y = ry + 42.0
        inner_w = rw - 18.0
        inner_h = max(60.0, rh - 51.0)
        p_gap = 8.0

        if all("row" in p and p["row"] is not None for p in panels):
            row_map: dict[int, list[dict[str, Any]]] = {}
            for p in panels:
                row_map.setdefault(int(p["row"]), []).append(p)
            panel_rows = [row_map[k] for k in sorted(row_map.keys())]
        else:
            is_tall_col = inner_h > inner_w * 1.12
            max_per_row = 1 if (is_tall_col or inner_w < 440) else (2 if inner_w < 800 else 3)
            panel_rows = []
            cur_row: list[dict[str, Any]] = []
            for p in panels:
                span_full = bool(p.get("full_width"))
                if span_full and max_per_row >= 2:
                    if cur_row:
                        panel_rows.append(cur_row)
                        cur_row = []
                    panel_rows.append([p])
                else:
                    cur_row.append(p)
                    if len(cur_row) >= max_per_row:
                        panel_rows.append(cur_row)
                        cur_row = []
            if cur_row:
                panel_rows.append(cur_row)

        row_needs: list[float] = []
        for prow in panel_rows:
            est_pw = (inner_w - p_gap * (len(prow) - 1)) / max(1, len(prow))
            row_needs.append(max(_estimate_panel_need(p, est_pw, base_fs) for p in prow))
        tot_need = max(1.0, sum(row_needs))
        avail_rows_h = max(40.0, inner_h - p_gap * (len(panel_rows) - 1))

        _BLOCK_MAX_H = {
            "metric_cards": 64.0,
            "flow_chain": 62.0,
            "checklist": 110.0,
            "bullet_list": 140.0,
            "icon_grid": 150.0,
            "table_mini": 130.0,
            "mini_chart": 185.0,
            "equation_box": 125.0,
            "tensor_arch": 135.0,
            "matrix_grid": 145.0,
            "mini_graph": 145.0,
        }
        _FLEX_KINDS = {"mini_chart", "illustration", "equation_box", "tensor_arch", "matrix_grid", "mini_graph"}

        cur_y = inner_y
        for ri_row, prow in enumerate(panel_rows):
            row_h = avail_rows_h * (row_needs[ri_row] / tot_need)
            p_weights = []
            for p in prow:
                ww = float(p.get("width_weight") or 1.0)
                if any(b.get("kind") in ("equation_box", "mini_chart", "flow_chain", "table_mini") for b in (p.get("blocks") or [])):
                    ww *= 1.15
                p_weights.append(max(0.5, ww))
            tot_pw = sum(p_weights)
            avail_row_w = inner_w - p_gap * (len(prow) - 1)
            cur_x = inner_x
            for pi_col, p in enumerate(prow):
                pw = avail_row_w * (p_weights[pi_col] / tot_pw)
                p["x"], p["y"], p["w"], p["h"] = round(cur_x, 1), round(cur_y, 1), round(pw, 1), round(row_h, 1)
                blocks = p.get("blocks") or []
                if blocks:
                    bx = cur_x + 8.0
                    by = cur_y + 30.0
                    bw = max(60.0, pw - 16.0)
                    bh_avail = max(24.0, row_h - 36.0)
                    b_gap = 6.0

                    # Side-by-side horizontal block pairing inside wide panels (matches style_reference.png!)
                    use_sbs = len(blocks) == 2 and (
                        bool(p.get("side_by_side"))
                        or (pw >= 450 and any(b.get("kind") in ("equation_box", "mini_chart", "matrix_grid", "mini_graph", "tensor_arch", "table_mini") for b in blocks))
                    )
                    if use_sbs:
                        w1 = (bw - 8.0) * 0.56
                        w2 = bw - 8.0 - w1
                        h1 = min(bh_avail, max(_estimate_block_height(blocks[0], w1, base_fs), bh_avail * 0.88))
                        h2 = min(bh_avail, max(_estimate_block_height(blocks[1], w2, base_fs), bh_avail * 0.88))
                        blocks[0]["x"], blocks[0]["y"], blocks[0]["w"], blocks[0]["h"] = round(bx, 1), round(by + (bh_avail - h1) / 2.0, 1), round(w1, 1), round(h1, 1)
                        blocks[1]["x"], blocks[1]["y"], blocks[1]["w"], blocks[1]["h"] = round(bx + w1 + 8.0, 1), round(by + (bh_avail - h2) / 2.0, 1), round(w2, 1), round(h2, 1)
                    else:
                        b_needs = [_estimate_block_height(b, bw, base_fs) for b in blocks]
                        b_avail_net = max(20.0, bh_avail - b_gap * (len(blocks) - 1))
                        total_need_b = sum(b_needs)
                        if total_need_b >= b_avail_net:
                            b_hs = [b_avail_net * (nh / max(1.0, total_need_b)) for nh in b_needs]
                        else:
                            b_hs = list(b_needs)
                            extra = b_avail_net - total_need_b
                            flex_idxs = [i for i, b in enumerate(blocks) if b.get("kind") in _FLEX_KINDS]
                            targets = flex_idxs if flex_idxs else list(range(len(blocks)))
                            for ti_b in targets:
                                cap = _BLOCK_MAX_H.get(str(blocks[ti_b].get("kind")), 200.0)
                                add = min(extra / max(1, len(targets)), max(0.0, cap - b_hs[ti_b]))
                                b_hs[ti_b] += add
                        used_h = sum(b_hs) + b_gap * (len(blocks) - 1)
                        cur_by = by + max(0.0, (bh_avail - used_h) * 0.42)
                        for bi, blk in enumerate(blocks):
                            blk["x"], blk["y"], blk["w"], blk["h"] = round(bx, 1), round(cur_by, 1), round(bw, 1), round(b_hs[bi], 1)
                            cur_by += b_hs[bi] + b_gap
                cur_x += pw + p_gap
            cur_y += row_h + p_gap

    out["regions"] = regions
    return out


# ---------- Gutter Connector Geometry (1:1 Shared Across SVG & PPTX) ----------
def _compute_framework_connectors(bp: dict[str, Any]) -> list[dict[str, Any]]:
    regions = bp.get("regions") or []
    rmap = {r["id"]: r for r in regions}
    out: list[dict[str, Any]] = []
    pair_counts: dict[tuple[str, str], int] = {}

    for conn in bp.get("connectors") or []:
        u, v = str(conn.get("from") or ""), str(conn.get("to") or "")
        if u not in rmap or v not in rmap or u == v:
            continue
        a, b = rmap[u], rmap[v]
        ax, ay, aw, ah = float(a["x"]), float(a["y"]), float(a["w"]), float(a["h"])
        bx, by, bw, bh = float(b["x"]), float(b["y"]), float(b["w"]), float(b["h"])
        key = (u, v)
        pair_counts[key] = pair_counts.get(key, 0) + 1
        off = (pair_counts[key] - 1) * 14.0

        # Check horizontal overlap & vertical overlap to pick shortest gutter jump!
        v_ov_lo, v_ov_hi = max(ay + 36, by + 36), min(ay + ah - 18, by + bh - 18)
        h_ov_lo, h_ov_hi = max(ax + 24, bx + 24), min(ax + aw - 24, bx + bw - 24)

        pts: list[tuple[float, float]]
        if bx >= ax + aw - 4 and v_ov_hi > v_ov_lo:
            y_mid = (v_ov_lo + v_ov_hi) / 2.0 + off
            pts = [(ax + aw + 1, y_mid), (bx - 2, y_mid)]
        elif ax >= bx + bw - 4 and v_ov_hi > v_ov_lo:
            y_mid = (v_ov_lo + v_ov_hi) / 2.0 + off
            pts = [(ax - 1, y_mid), (bx + bw + 2, y_mid)]
        elif by >= ay + ah - 4 and h_ov_hi > h_ov_lo:
            x_mid = (h_ov_lo + h_ov_hi) / 2.0 + off
            pts = [(x_mid, ay + ah + 1), (x_mid, by - 2)]
        elif ay >= by + bh - 4 and h_ov_hi > h_ov_lo:
            x_mid = (h_ov_lo + h_ov_hi) / 2.0 + off
            pts = [(x_mid, ay - 1), (x_mid, by + bh + 2)]
        else:
            # Diagonal non-adjacent regions -> route cleanly via intermediate gutter elbow!
            if bx > ax + aw:
                gx = ax + aw + (bx - (ax + aw)) / 2.0
                pts = [(ax + aw + 1, ay + ah * 0.5), (gx, ay + ah * 0.5), (gx, by + bh * 0.5), (bx - 2, by + bh * 0.5)]
            elif by > ay + ah:
                gy = ay + ah + (by - (ay + ah)) / 2.0
                pts = [(ax + aw * 0.5, ay + ah + 1), (ax + aw * 0.5, gy), (bx + bw * 0.5, gy), (bx + bw * 0.5, by - 2)]
            else:
                gy = max(8.0, min(ay, by) - 9.0)
                pts = [(ax + aw * 0.5, ay - 1), (ax + aw * 0.5, gy), (bx + bw * 0.5, gy), (bx + bw * 0.5, by - 2)]

        # Midpoint of longest segment for optional compact pill label
        best_seg = max(
            ((pts[i], pts[i + 1]) for i in range(len(pts) - 1)),
            key=lambda s: math.hypot(s[1][0] - s[0][0], s[1][1] - s[0][1]),
        )
        lx = (best_seg[0][0] + best_seg[1][0]) / 2.0
        ly = (best_seg[0][1] + best_seg[1][1]) / 2.0
        out.append({
            "points": pts,
            "lx": lx,
            "ly": ly,
            "label": str(conn.get("label") or "").strip(),
            "style": str(conn.get("style") or "main"),
            "color": str(conn.get("color") or ""),
        })
    return out


# ---------- SVG Rendering of Each Block Kind ----------
def _render_block_svg(blk: dict[str, Any], theme: dict[str, Any], base_fs: float, parts: list[str]) -> None:
    kind = str(blk.get("kind") or "bullet_list")
    x, y, w, h = float(blk["x"]), float(blk["y"]), float(blk["w"]), float(blk["h"])
    tones = theme["tones"]
    t_key = str(blk.get("tone") or "blue")
    t_hdr, t_bdr, t_txt, t_soft = tones.get(t_key, tones["blue"])
    fs = base_fs

    if kind == "icon_grid":
        items = blk.get("items") or []
        if not items:
            return
        cols = max(1, min(4, int(blk.get("cols") or (3 if w >= 330 else 2 if w >= 190 else 1))))
        rows = max(1, math.ceil(len(items) / cols))
        gap = 5.0
        cw = (w - gap * (cols - 1)) / cols
        ch = (h - gap * (rows - 1)) / rows
        for idx, it in enumerate(items):
            ri, ci = divmod(idx, cols)
            cx, cy = x + ci * (cw + gap), y + ri * (ch + gap)
            it_hdr, it_bdr, it_txt, it_soft = tones.get(str(it.get("tone") or t_key), tones["blue"])
            parts.append(f'<rect x="{cx:.1f}" y="{cy:.1f}" width="{cw:.1f}" height="{ch:.1f}" rx="5" fill="{it_soft}" stroke="{it_bdr}" stroke-width="0.9"/>')
            ico_sz = min(20.0, ch - 10.0)
            ico_k = str(it.get("icon") or "layers")
            parts.append(f'<g transform="translate({cx + 5:.1f},{cy + (ch - ico_sz)/2:.1f}) scale({ico_sz / 24.0:.3f})">{_icon_svg_inner(ico_k, it_txt)}</g>')
            tx = cx + 8.0 + ico_sz
            tw = max(24.0, cw - ico_sz - 12.0)
            title = str(it.get("title") or "")
            sub = str(it.get("sub") or "")
            t_fs = min(fs - 0.5, 12.2)
            s_fs = min(fs - 1.8, 10.6)
            t_lines = wrap_text_real(title, tw, t_fs, bold=True)[:2]
            if sub:
                ty = cy + ch * 0.40 - (len(t_lines) - 1) * t_fs * 0.45
                for li, ln in enumerate(t_lines):
                    parts.append(f'<text x="{tx + tw/2:.1f}" y="{ty + li * (t_fs * 1.15):.1f}" text-anchor="middle" font-size="{t_fs:.1f}" font-weight="600" fill="{it_txt}">{render_inline_math_svg_tspans(ln, t_fs)}</text>')
                sub_ln = wrap_text_real(sub, tw, s_fs)[0]
                parts.append(f'<text x="{tx + tw/2:.1f}" y="{cy + ch * 0.78:.1f}" text-anchor="middle" font-size="{s_fs:.1f}" fill="{theme["muted"]}">{render_inline_math_svg_tspans(sub_ln, s_fs)}</text>')
            else:
                ty = cy + ch / 2.0 + t_fs * 0.35 - (len(t_lines) - 1) * t_fs * 0.55
                for li, ln in enumerate(t_lines):
                    parts.append(f'<text x="{tx + tw/2:.1f}" y="{ty + li * (t_fs * 1.18):.1f}" text-anchor="middle" font-size="{t_fs:.1f}" font-weight="600" fill="{it_txt}">{render_inline_math_svg_tspans(ln, t_fs)}</text>')
        return

    if kind == "flow_chain":
        steps = blk.get("steps") or []
        if not steps:
            return
        n = len(steps)
        arrow_gap = min(14.0, max(9.0, w * 0.052))
        op_w = 24.0 if w >= 210 else 20.0
        step_ws = [op_w if str(s.get("shape")) == "op" else 100.0 for s in steps]
        fixed_op_w = sum(sw for sw in step_ws if sw == op_w)
        n_boxes = sum(1 for sw in step_ws if sw > op_w)
        box_w = max(24.0, (w - fixed_op_w - arrow_gap * max(0, n - 1)) / max(1, n_boxes))
        cur_x = x
        bh = min(h - 6.0, 50.0)
        by = y + (h - bh) / 2.0
        for idx, st in enumerate(steps):
            shape = str(st.get("shape") or "box")
            sw = op_w if shape == "op" else box_w
            st_hdr, st_bdr, st_txt, st_soft = tones.get(str(st.get("tone") or "blue"), tones["blue"])
            lbl = str(st.get("label") or "")
            sub = str(st.get("sub") or "")
            badge = str(st.get("badge") or "").lower()

            if shape == "op":
                cx, cy = cur_x + sw / 2.0, by + bh / 2.0
                parts.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{op_w/2 - 0.5:.1f}" fill="{st_hdr}" stroke="{st_bdr}" stroke-width="1.3"/>')
                parts.append(f'<text x="{cx:.1f}" y="{cy + 4.2:.1f}" text-anchor="middle" font-size="12.5" font-weight="700" fill="{st_txt}">{html.escape(lbl or "+")}</text>')
            elif shape == "stack":
                parts.append(f'<rect x="{cur_x + 3.5:.1f}" y="{by - 3.5:.1f}" width="{sw - 3.5:.1f}" height="{bh:.1f}" rx="5" fill="{st_soft}" stroke="{st_bdr}" stroke-width="0.9"/>')
                parts.append(f'<rect x="{cur_x + 1.8:.1f}" y="{by - 1.8:.1f}" width="{sw - 3.5:.1f}" height="{bh:.1f}" rx="5" fill="{st_soft}" stroke="{st_bdr}" stroke-width="0.95"/>')
                parts.append(f'<rect x="{cur_x:.1f}" y="{by:.1f}" width="{sw - 3.5:.1f}" height="{bh:.1f}" rx="5" fill="{st_hdr}" stroke="{st_bdr}" stroke-width="1.2"/>')
                sw_eff = sw - 3.5
                l_fs = min(fs - 1.5, 10.6 if sw_eff >= 64 else 9.0)
                lines = wrap_text_real(lbl, sw_eff - 6, l_fs, bold=True)[:2]
                ty = by + (bh * 0.40 if sub else bh * 0.54) - (len(lines) - 1) * l_fs * 0.48
                for li, ln in enumerate(lines):
                    parts.append(f'<text x="{cur_x + sw_eff/2:.1f}" y="{ty + li * (l_fs * 1.12):.1f}" text-anchor="middle" font-size="{l_fs:.1f}" font-weight="600" fill="{st_txt}">{render_inline_math_svg_tspans(ln, l_fs)}</text>')
                if sub:
                    s_fs_c = 8.8 if sw_eff >= 64 else 7.6
                    parts.append(f'<text x="{cur_x + sw_eff/2:.1f}" y="{by + bh - 6.5:.1f}" text-anchor="middle" font-size="{s_fs_c:.1f}" fill="{theme["muted"]}">{render_inline_math_svg_tspans(sub, s_fs_c)}</text>')
            elif shape in ("trapezoid", "trapezoid_inv"):
                ins = 6.0
                if shape == "trapezoid":
                    poly = f"{cur_x:.1f},{by:.1f} {cur_x+sw:.1f},{by+ins:.1f} {cur_x+sw:.1f},{by+bh-ins:.1f} {cur_x:.1f},{by+bh:.1f}"
                else:
                    poly = f"{cur_x:.1f},{by+ins:.1f} {cur_x+sw:.1f},{by:.1f} {cur_x+sw:.1f},{by+bh:.1f} {cur_x:.1f},{by+bh-ins:.1f}"
                parts.append(f'<polygon points="{poly}" fill="{st_hdr}" stroke="{st_bdr}" stroke-width="1.2" stroke-linejoin="round"/>')
                l_fs = min(fs - 1.5, 10.4 if sw >= 62 else 8.8)
                lines = wrap_text_real(lbl, sw - 8, l_fs, bold=True)[:2]
                ty = by + (bh * 0.42 if sub else bh * 0.54) - (len(lines) - 1) * l_fs * 0.48
                for li, ln in enumerate(lines):
                    parts.append(f'<text x="{cur_x + sw/2:.1f}" y="{ty + li * (l_fs * 1.12):.1f}" text-anchor="middle" font-size="{l_fs:.1f}" font-weight="600" fill="{st_txt}">{render_inline_math_svg_tspans(ln, l_fs)}</text>')
                if sub:
                    s_fs_c = 8.6 if sw >= 62 else 7.6
                    parts.append(f'<text x="{cur_x + sw/2:.1f}" y="{by + bh - 7.5:.1f}" text-anchor="middle" font-size="{s_fs_c:.1f}" fill="{theme["muted"]}">{render_inline_math_svg_tspans(sub, s_fs_c)}</text>')
            else:
                dash = ' stroke-dasharray="4,2.5"' if shape == "loss" else ""
                rx_v = min(bh / 2.0, sw / 2.0) if shape in ("pill", "loss") else 5.5
                parts.append(f'<rect x="{cur_x:.1f}" y="{by:.1f}" width="{sw:.1f}" height="{bh:.1f}" rx="{rx_v:.1f}" fill="{st_hdr if shape != "box" else st_soft}" stroke="{st_bdr}" stroke-width="1.15"{dash}/>')
                l_fs = min(fs - 1.5, 10.4 if sw >= 62 else 8.8)
                lines = wrap_text_real(lbl, sw - 6, l_fs, bold=True)[:2]
                ty = by + (bh * 0.41 if sub else bh * 0.54) - (len(lines) - 1) * l_fs * 0.48
                for li, ln in enumerate(lines):
                    parts.append(f'<text x="{cur_x + sw/2:.1f}" y="{ty + li * (l_fs * 1.12):.1f}" text-anchor="middle" font-size="{l_fs:.1f}" font-weight="600" fill="{st_txt}">{render_inline_math_svg_tspans(ln, l_fs)}</text>')
                if sub:
                    s_fs_c = 8.5 if sw >= 62 else 7.4
                    parts.append(f'<text x="{cur_x + sw/2:.1f}" y="{by + bh - 6.5:.1f}" text-anchor="middle" font-size="{s_fs_c:.1f}" fill="{theme["muted"]}">{render_inline_math_svg_tspans(sub, s_fs_c)}</text>')

            # Optional Frozen / Trainable / ×L micro-badge in top-right corner
            if badge and shape != "op":
                b_txt = "❄" if badge == "frozen" else ("🔥" if badge == "trainable" else badge)
                b_bg = "#E0F2FE" if badge == "frozen" else ("#FFEDD5" if badge == "trainable" else "#FFFFFF")
                b_fg = "#0369A1" if badge == "frozen" else ("#C2410C" if badge == "trainable" else st_txt)
                bw_pill = max(18.0, len(b_txt) * 6.5 + 8.0)
                parts.append(f'<rect x="{cur_x + sw - bw_pill - 2:.1f}" y="{by - 6:.1f}" width="{bw_pill:.1f}" height="13.5" rx="6.5" fill="{b_bg}" stroke="{st_bdr}" stroke-width="0.8"/>')
                parts.append(f'<text x="{cur_x + sw - bw_pill/2 - 2:.1f}" y="{by + 3.5:.1f}" text-anchor="middle" font-size="8.2" font-weight="700" fill="{b_fg}">{html.escape(b_txt)}</text>')

            # Connector arrow to next step (explicit triangle arrowhead for 100% PyMuPDF/browser fidelity)
            if idx < n - 1:
                ax1 = cur_x + sw + 1.5
                ax2 = cur_x + sw + arrow_gap - 1.5
                ay_m = by + bh / 2.0
                parts.append(f'<line x1="{ax1:.1f}" y1="{ay_m:.1f}" x2="{ax2 - 4.5:.1f}" y2="{ay_m:.1f}" stroke="{theme["arrow"]}" stroke-width="1.5"/>')
                parts.append(_svg_arrowhead(ax1, ay_m, ax2, ay_m, theme["arrow"], size=6.2))
            cur_x += sw + arrow_gap
        return

    if kind == "equation_box":
        parts.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="5" fill="{t_soft}" stroke="{t_bdr}" stroke-width="0.9"/>')
        top_off = 0.0
        if blk.get("title"):
            top_off = 15.0
            parts.append(f'<text x="{x + 8:.1f}" y="{y + 12.5:.1f}" font-size="9.5" font-weight="600" fill="{t_txt}">{html.escape(str(blk["title"]))}</text>')
        rendered = _render_latex_math_png_b64(str(blk.get("latex") or ""), font_pt=fs + 1.0, color_hex=theme["ink"])
        box_y, box_h = y + top_off + 3.0, max(18.0, h - top_off - 6.0)
        box_w = max(30.0, w - 12.0)
        if rendered:
            b64_png, nat_w, nat_h = rendered
            sc = min(1.0, box_w / max(1.0, nat_w), box_h / max(1.0, nat_h))
            dw, dh = nat_w * sc, nat_h * sc
            dx, dy = x + (w - dw) / 2.0, box_y + (box_h - dh) / 2.0
            parts.append(f'<image href="data:image/png;base64,{b64_png}" x="{dx:.1f}" y="{dy:.1f}" width="{dw:.1f}" height="{dh:.1f}" preserveAspectRatio="xMidYMid meet"/>')
        else:
            uni = latex_to_unicode(str(blk.get("latex") or ""))
            lines = wrap_text_real(uni, box_w, fs - 0.8)[:3]
            ly = box_y + box_h / 2.0 - (len(lines) - 1) * (fs * 0.6) + fs * 0.35
            for li, ln in enumerate(lines):
                parts.append(f'<text x="{x + w/2:.1f}" y="{ly + li * (fs * 1.2):.1f}" text-anchor="middle" font-size="{fs - 0.8:.1f}" font-family="\'Cambria Math\',serif" fill="{theme["ink"]}">{html.escape(ln)}</text>')
        return

    if kind in ("bullet_list", "checklist"):
        items = blk.get("items") or []
        numbered = bool(blk.get("numbered", False))
        is_chk = kind == "checklist"
        # Auto-fit font size so items never overflow h (larger, crisper publication readability!)
        cur_fs = min(fs - 0.2, 12.6)
        wrapped_all: list[list[str]] = []
        while cur_fs >= 9.4:
            lh = cur_fs * 1.32
            wrapped_all = [wrap_text_real(str(it), w - 20.0, cur_fs) for it in items]
            tot_h = sum(len(ls) * lh + 2.8 for ls in wrapped_all)
            if tot_h <= h + 2.0:
                break
            cur_fs -= 0.5
        lh = cur_fs * 1.32
        cy = y + cur_fs + 1.0
        for idx, (raw_it, lines) in enumerate(zip(items, wrapped_all)):
            if cy > y + h + 2:
                break
            if is_chk:
                parts.append(f'<path d="M {x + 2.5:.1f} {cy - 3.5:.1f} L {x + 5.2:.1f} {cy - 0.8:.1f} L {x + 10.5:.1f} {cy - 6.8:.1f}" fill="none" stroke="{theme["check_color"]}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/>')
            elif numbered:
                parts.append(f'<circle cx="{x + 6.5:.1f}" cy="{cy - 3.5:.1f}" r="5.6" fill="{t_hdr}" stroke="{t_bdr}" stroke-width="0.9"/>')
                parts.append(f'<text x="{x + 6.5:.1f}" y="{cy - 0.5:.1f}" text-anchor="middle" font-size="8.0" font-weight="700" fill="{t_txt}">{idx + 1}</text>')
            else:
                parts.append(f'<circle cx="{x + 5.0:.1f}" cy="{cy - 3.4:.1f}" r="2.2" fill="{theme["ink"]}"/>')
            for li, ln in enumerate(lines):
                if cy > y + h + 2:
                    break
                # Bold prefix before ":" if **...** or Lead:
                m_lead = re.match(r"^\*\*([^*]+)\*\*(.*)$", ln)
                if m_lead:
                    parts.append(
                        f'<text x="{x + 15.0:.1f}" y="{cy:.1f}" font-size="{cur_fs:.1f}" fill="{theme["ink"]}">'
                        f'<tspan font-weight="700">{render_inline_math_svg_tspans(m_lead.group(1), cur_fs)}</tspan>'
                        f'{render_inline_math_svg_tspans(m_lead.group(2), cur_fs)}</text>'
                    )
                else:
                    parts.append(f'<text x="{x + 15.0:.1f}" y="{cy:.1f}" font-size="{cur_fs:.1f}" fill="{theme["ink"]}">{render_inline_math_svg_tspans(ln, cur_fs)}</text>')
                cy += lh
            cy += 2.2
        return

    if kind == "metric_cards":
        items = blk.get("items") or []
        if not items:
            return
        gap = 6.0
        cw = (w - gap * (len(items) - 1)) / len(items)
        for idx, it in enumerate(items):
            cx = x + idx * (cw + gap)
            m_hdr, m_bdr, m_txt, m_soft = tones.get(str(it.get("tone") or "peach"), tones["peach"])
            parts.append(f'<rect x="{cx:.1f}" y="{y:.1f}" width="{cw:.1f}" height="{h:.1f}" rx="5.5" fill="{m_hdr}" stroke="{m_bdr}" stroke-width="1.1"/>')
            parts.append(f'<text x="{cx + cw/2:.1f}" y="{y + h * 0.32:.1f}" text-anchor="middle" font-size="11.0" font-weight="700" fill="{m_txt}">{html.escape(str(it.get("label") or ""))}</text>')
            parts.append(f'<text x="{cx + cw/2:.1f}" y="{y + h * 0.68:.1f}" text-anchor="middle" font-size="16.5" font-weight="800" fill="{m_txt}">{html.escape(str(it.get("value") or ""))}</text>')
            if it.get("sub"):
                parts.append(f'<text x="{cx + cw/2:.1f}" y="{y + h - 5:.1f}" text-anchor="middle" font-size="9.8" fill="{theme["muted"]}">{html.escape(str(it["sub"]))}</text>')
        return

    if kind == "tensor_arch":
        variant = str(blk.get("variant") or "conv_pyramid")
        labels = list(blk.get("labels") or ["C1", "C2", "C3", "C4"])
        caption = str(blk.get("caption") or "")
        parts.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="5" fill="{t_soft}" stroke="{t_bdr}" stroke-width="0.85"/>')
        draw_h = h - (16.0 if caption else 4.0)
        if variant == "token_strip":
            n_tok = max(4, min(10, len(labels) if len(labels) >= 4 else 8))
            sq = min(22.0, (w - 28.0) / n_tok - 4.0, draw_h - 16.0)
            tot_w = n_tok * sq + (n_tok - 1) * 4.5
            sx0 = x + (w - tot_w) / 2.0
            sy0 = y + (draw_h - sq) / 2.0 - 2.0
            palette_seq = [tones["blue"][0], tones["blue"][1], tones["lavender"][1], tones["mint"][1], tones["peach"][1]]
            for ti in range(n_tok):
                tx0 = sx0 + ti * (sq + 4.5)
                pruned = (ti in (n_tok - 3, n_tok - 2)) and n_tok >= 6
                fc = "#E2E8F0" if pruned else palette_seq[ti % len(palette_seq)]
                op = "0.45" if pruned else "0.85"
                dash = ' stroke-dasharray="2,2"' if pruned else ""
                parts.append(f'<rect x="{tx0:.1f}" y="{sy0:.1f}" width="{sq:.1f}" height="{sq:.1f}" rx="3" fill="{fc}" fill-opacity="{op}" stroke="{t_txt}" stroke-width="0.9"{dash}/>')
                lbl_t = labels[ti] if ti < len(labels) else f"t{ti+1}"
                parts.append(f'<text x="{tx0 + sq/2:.1f}" y="{sy0 + sq + 10.5:.1f}" text-anchor="middle" font-size="8.0" fill="{theme["muted"]}">{html.escape(str(lbl_t)[:5])}</text>')
        elif variant == "unet":
            cx_m = x + w / 2.0
            cy_m = y + draw_h / 2.0
            span = min(w * 0.40, 110.0)
            hh = min(draw_h * 0.38, 22.0)
            parts.append(f'<polygon points="{cx_m-span:.1f},{cy_m-hh:.1f} {cx_m-16:.1f},{cy_m-hh*0.45:.1f} {cx_m-16:.1f},{cy_m+hh*0.45:.1f} {cx_m-span:.1f},{cy_m+hh:.1f}" fill="{t_hdr}" stroke="{t_txt}" stroke-width="1.1"/>')
            parts.append(f'<rect x="{cx_m-12:.1f}" y="{cy_m-hh*0.42:.1f}" width="24" height="{hh*0.84:.1f}" rx="3" fill="{t_bdr}" stroke="{t_txt}" stroke-width="1.1"/>')
            parts.append(f'<polygon points="{cx_m+16:.1f},{cy_m-hh*0.45:.1f} {cx_m+span:.1f},{cy_m-hh:.1f} {cx_m+span:.1f},{cy_m+hh:.1f} {cx_m+16:.1f},{cy_m+hh*0.45:.1f}" fill="{tones["mint"][0]}" stroke="{tones["mint"][2]}" stroke-width="1.1"/>')
            parts.append(f'<path d="M {cx_m-span*0.65:.1f} {cy_m-hh*0.78:.1f} Q {cx_m:.1f} {cy_m-hh-10:.1f} {cx_m+span*0.65:.1f} {cy_m-hh*0.78:.1f}" fill="none" stroke="{theme["arrow"]}" stroke-width="1.1" stroke-dasharray="3,2" marker-end="url(#fw-arrow)"/>')
        else:
            # 2.5D isometric Conv Pyramid / Stack
            n_st = min(5, max(3, len(labels)))
            step_x = min(56.0, (w - 36.0) / n_st)
            sx0 = x + (w - step_x * n_st) / 2.0 + 4.0
            max_bh = max(24.0, draw_h - 18.0)
            for si in range(n_st):
                frac = 1.0 - (si * 0.17 if variant == "conv_pyramid" else 0.04 * si)
                bh_i = max(14.0, max_bh * frac)
                bw_i = max(12.0, step_x * 0.42)
                bx_i = sx0 + si * step_x
                by_i = y + (draw_h - bh_i) / 2.0 - 2.0
                dx, dy = 7.0, -5.0
                alpha = 0.25 + si * 0.16
                parts.append(f'<polygon points="{bx_i:.1f},{by_i:.1f} {bx_i+dx:.1f},{by_i+dy:.1f} {bx_i+bw_i+dx:.1f},{by_i+dy:.1f} {bx_i+bw_i:.1f},{by_i:.1f}" fill="{t_bdr}" fill-opacity="{alpha*0.7:.2f}" stroke="{t_txt}" stroke-width="0.9"/>')
                parts.append(f'<polygon points="{bx_i+bw_i:.1f},{by_i:.1f} {bx_i+bw_i+dx:.1f},{by_i+dy:.1f} {bx_i+bw_i+dx:.1f},{by_i+bh_i+dy:.1f} {bx_i+bw_i:.1f},{by_i+bh_i:.1f}" fill="{t_bdr}" fill-opacity="{min(0.95, alpha+0.15):.2f}" stroke="{t_txt}" stroke-width="0.9"/>')
                parts.append(f'<rect x="{bx_i:.1f}" y="{by_i:.1f}" width="{bw_i:.1f}" height="{bh_i:.1f}" fill="{t_bdr}" fill-opacity="{alpha:.2f}" stroke="{t_txt}" stroke-width="1.0"/>')
                lbl_s = labels[si] if si < len(labels) else f"F{si+1}"
                parts.append(f'<text x="{bx_i + bw_i/2:.1f}" y="{by_i + bh_i + 10.5:.1f}" text-anchor="middle" font-size="8.2" fill="{theme["muted"]}">{html.escape(str(lbl_s)[:10])}</text>')
                if si < n_st - 1:
                    ax1_t, ax2_t, ay_t = bx_i + bw_i + dx + 2.0, bx_i + step_x - 2.0, y + draw_h / 2.0 - 2.0
                    parts.append(f'<line x1="{ax1_t:.1f}" y1="{ay_t:.1f}" x2="{ax2_t - 4.0:.1f}" y2="{ay_t:.1f}" stroke="{theme["arrow"]}" stroke-width="1.2"/>')
                    parts.append(_svg_arrowhead(ax1_t, ay_t, ax2_t, ay_t, theme["arrow"], size=5.2))
        if caption:
            parts.append(f'<text x="{x + w/2:.1f}" y="{y + h - 4.5:.1f}" text-anchor="middle" font-size="9.2" font-weight="600" fill="{t_txt}" xml:space="preserve">{render_inline_math_svg_tspans(caption, 9.2)}</text>')
        return

    if kind == "matrix_grid":
        rows = max(3, min(7, int(blk.get("rows") or 5)))
        cols = max(3, min(7, int(blk.get("cols") or 5)))
        vals = blk.get("values") or []
        legend = blk.get("legend") or ["High weight", "Medium", "Low"]
        notes = blk.get("notes") or []
        sw_cols = [t_txt, t_bdr, "#E2E8F0"]
        if w < 215:
            # Narrow panel -> center grid cleanly on top, horizontal legend + notes cleanly underneath (zero overflow!)
            cell = min((h - 54.0) / rows, (w - 20.0) / cols, 22.0)
            gx0 = x + (w - cols * cell) / 2.0
            gy0 = y + 6.0
            for ri in range(rows):
                for ci in range(cols):
                    v = float(vals[ri][ci]) if (ri < len(vals) and ci < len(vals[ri])) else (0.92 if ri == ci else (0.55 if abs(ri - ci) == 1 else 0.14))
                    c_fill = t_txt if v >= 0.72 else (t_bdr if v >= 0.38 else "#F1F5F9")
                    op = "0.85" if v >= 0.72 else ("0.55" if v >= 0.38 else "1.0")
                    parts.append(f'<rect x="{gx0 + ci*cell:.1f}" y="{gy0 + ri*cell:.1f}" width="{cell - 1.2:.1f}" height="{cell - 1.2:.1f}" rx="2" fill="{c_fill}" fill-opacity="{op}" stroke="#CBD5E1" stroke-width="0.65"/>')
            ly = gy0 + rows * cell + 14.0
            n_lg = min(3, len(legend))
            slot_lg = w / max(1, n_lg)
            for li, lg in enumerate(legend[:3]):
                lx_i = x + li * slot_lg + 4.0
                parts.append(f'<rect x="{lx_i:.1f}" y="{ly - 7.5:.1f}" width="8" height="8" rx="1.6" fill="{sw_cols[li % 3]}" stroke="#94A3B8" stroke-width="0.6"/>')
                parts.append(f'<text x="{lx_i + 11:.1f}" y="{ly:.1f}" font-size="8.6" fill="{theme["ink"]}">{render_inline_math_svg_tspans(str(lg)[:10], 8.6)}</text>')
            ly += 14.0
            for nt in notes[:2]:
                parts.append(f'<text x="{x + w/2:.1f}" y="{ly:.1f}" text-anchor="middle" font-size="8.8" fill="{theme["muted"]}">• {render_inline_math_svg_tspans(str(nt), 8.8)}</text>')
                ly += 12.5
        else:
            cell = min((h - 16.0) / rows, (w * 0.45) / cols, 22.0)
            grid_h = rows * cell
            gx0, gy0 = x + 6.0, y + (h - grid_h) / 2.0
            for ri in range(rows):
                for ci in range(cols):
                    v = float(vals[ri][ci]) if (ri < len(vals) and ci < len(vals[ri])) else (0.92 if ri == ci else (0.55 if abs(ri - ci) == 1 else 0.14))
                    c_fill = t_txt if v >= 0.72 else (t_bdr if v >= 0.38 else "#F1F5F9")
                    op = "0.85" if v >= 0.72 else ("0.55" if v >= 0.38 else "1.0")
                    parts.append(f'<rect x="{gx0 + ci*cell:.1f}" y="{gy0 + ri*cell:.1f}" width="{cell - 1.2:.1f}" height="{cell - 1.2:.1f}" rx="2" fill="{c_fill}" fill-opacity="{op}" stroke="#CBD5E1" stroke-width="0.65"/>')
            lx0 = gx0 + cols * cell + 10.0
            n_leg_lines = (1 if blk.get("title") else 0) + min(3, len(legend)) + min(3, len(notes))
            ly = y + max(16.0, (h - n_leg_lines * 14.5) / 2.0 + 10.0)
            if blk.get("title"):
                parts.append(f'<text x="{lx0:.1f}" y="{ly:.1f}" font-size="10.0" font-weight="700" fill="{t_txt}">{html.escape(str(blk["title"]))}</text>')
                ly += 15.5
            for li, lg in enumerate(legend[:3]):
                parts.append(f'<rect x="{lx0:.1f}" y="{ly - 8.0:.1f}" width="9" height="9" rx="1.8" fill="{sw_cols[li % 3]}" stroke="#94A3B8" stroke-width="0.6"/>')
                parts.append(f'<text x="{lx0 + 13:.1f}" y="{ly:.1f}" font-size="9.2" fill="{theme["ink"]}">{render_inline_math_svg_tspans(str(lg), 9.2)}</text>')
                ly += 14.5
            for nt in notes[:3]:
                parts.append(f'<text x="{lx0:.1f}" y="{ly:.1f}" font-size="9.0" fill="{theme["muted"]}">• {render_inline_math_svg_tspans(str(nt), 9.0)}</text>')
                ly += 13.5
        return

    if kind == "mini_graph":
        gnodes = blk.get("nodes") or []
        gedges = blk.get("edges") or []
        notes = blk.get("notes") or []
        has_notes = bool(notes) and w >= 260
        gw = w * (0.50 if has_notes else 0.96)
        gx0, gy0 = x + 4.0, y + 4.0
        gh = h - 8.0
        parts.append(f'<rect x="{gx0:.1f}" y="{gy0:.1f}" width="{gw:.1f}" height="{gh:.1f}" rx="5" fill="{t_soft}" stroke="{t_bdr}" stroke-width="0.8"/>')
        nmap: dict[str, tuple[float, float]] = {}
        for gn in gnodes:
            nx = gx0 + 16.0 + max(0.0, min(1.0, float(gn.get("x", 0.5)))) * max(20.0, gw - 32.0)
            ny = gy0 + 14.0 + max(0.0, min(1.0, float(gn.get("y", 0.5)))) * max(20.0, gh - 28.0)
            nmap[str(gn["id"])] = (nx, ny)
        for ge in gedges:
            u, v = str(ge.get("from", "")), str(ge.get("to", ""))
            if u in nmap and v in nmap:
                (x1, y1), (x2, y2) = nmap[u], nmap[v]
                dash = ' stroke-dasharray="3.5,2.5"' if ge.get("dashed") else ""
                ec = "#DC2626" if ge.get("dashed") else theme["arrow"]
                parts.append(f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="{ec}" stroke-width="1.25"{dash}/>')
        for gn in gnodes:
            nx, ny = nmap[str(gn["id"])]
            nh, nb, nt, _ = tones.get(str(gn.get("tone") or "blue"), tones["blue"])
            parts.append(f'<circle cx="{nx:.1f}" cy="{ny:.1f}" r="9.5" fill="{nh}" stroke="{nb}" stroke-width="1.3"/>')
            parts.append(f'<text x="{nx:.1f}" y="{ny + 3.0:.1f}" text-anchor="middle" font-size="8.0" font-weight="600" fill="{nt}">{html.escape(str(gn.get("label") or "")[:6])}</text>')
        if has_notes:
            nx0 = gx0 + gw + 8.0
            ny0 = y + 14.0
            if blk.get("title"):
                parts.append(f'<text x="{nx0:.1f}" y="{ny0:.1f}" font-size="9.5" font-weight="700" fill="{t_txt}">{html.escape(str(blk["title"]))}</text>')
                ny0 += 13.5
            for nt in notes[:4]:
                for ln in wrap_text_real(f"• {nt}", w - gw - 16.0, 8.6)[:2]:
                    parts.append(f'<text x="{nx0:.1f}" y="{ny0:.1f}" font-size="8.6" fill="{theme["ink"]}">{render_inline_math_svg_tspans(ln, 8.6)}</text>')
                    ny0 += 11.5
        return

    if kind == "mini_chart":
        ctype = str(blk.get("chart_type") or "line")
        series = blk.get("series") or []
        notes = blk.get("notes") or []
        has_notes = bool(notes) and w >= 290
        cw = w * (0.60 if has_notes else 0.98)
        has_leg = ctype != "bell" and len(series) > 0
        title_h = 16.0 if blk.get("title") else 2.0
        leg_items = [(str(s.get("name") or f"S{i+1}")[:15], str(s.get("color") or theme["chart_colors"][i % len(theme["chart_colors"])]), bool(s.get("dashed") or i == 1)) for i, s in enumerate(series[:3])]
        leg_widths = [18.0 + measure_text_px(nm, 9.2, bold=True) + 10.0 for nm, _, _ in leg_items]
        pw_est = max(60.0, cw - 44.0)
        leg_two_rows = has_leg and (sum(leg_widths) > pw_est + 6.0)
        leg_h = (28.0 if leg_two_rows else 16.0) if has_leg else 0.0
        px0, py0 = x + 36.0, y + title_h + leg_h + 4.0
        pw = max(60.0, cw - 44.0)
        ph = max(48.0, h - title_h - leg_h - 24.0)
        if blk.get("title"):
            parts.append(f'<text x="{px0 + pw/2:.1f}" y="{y + 13.0:.1f}" text-anchor="middle" font-size="11.2" font-weight="700" fill="{theme["ink"]}">{html.escape(str(blk["title"]))}</text>')
        # Dedicated legend bar strictly ABOVE the plot area (auto 1-row or 2-row -> ZERO overlap!)
        if has_leg:
            if leg_two_rows:
                for si, (nm, col, is_d) in enumerate(leg_items):
                    ly_bar = y + title_h + 11.0 + si * 12.5
                    lx_i = px0 + (pw - leg_widths[si] + 10.0) / 2.0
                    dash_l = ' stroke-dasharray="3.5,2"' if is_d and ctype == "line" else ""
                    parts.append(f'<line x1="{lx_i:.1f}" y1="{ly_bar - 3.0:.1f}" x2="{lx_i + 13:.1f}" y2="{ly_bar - 3.0:.1f}" stroke="{col}" stroke-width="2.2"{dash_l}/>')
                    parts.append(f'<text x="{lx_i + 17:.1f}" y="{ly_bar:.1f}" font-size="9.2" font-weight="600" fill="{theme["ink"]}">{html.escape(nm)}</text>')
            else:
                cur_lx = px0 + (pw - sum(leg_widths) + 10.0) / 2.0
                ly_bar = y + title_h + 11.5
                for si, (nm, col, is_d) in enumerate(leg_items):
                    dash_l = ' stroke-dasharray="3.5,2"' if is_d and ctype == "line" else ""
                    parts.append(f'<line x1="{cur_lx:.1f}" y1="{ly_bar - 3.0:.1f}" x2="{cur_lx + 13:.1f}" y2="{ly_bar - 3.0:.1f}" stroke="{col}" stroke-width="2.2"{dash_l}/>')
                    parts.append(f'<text x="{cur_lx + 17:.1f}" y="{ly_bar:.1f}" font-size="9.2" font-weight="600" fill="{theme["ink"]}">{html.escape(nm)}</text>')
                    cur_lx += leg_widths[si]
        # Axes & subtle grid
        parts.append(f'<rect x="{px0:.1f}" y="{py0:.1f}" width="{pw:.1f}" height="{ph:.1f}" fill="#FFFFFF" stroke="#E2E8F0" stroke-width="0.9"/>')
        for gi in (1, 2, 3):
            gy_i = py0 + ph * gi / 4.0
            parts.append(f'<line x1="{px0:.1f}" y1="{gy_i:.1f}" x2="{px0 + pw:.1f}" y2="{gy_i:.1f}" stroke="#F1F5F9" stroke-width="0.8"/>')
        parts.append(f'<path d="M {px0:.1f} {py0:.1f} V {py0 + ph:.1f} H {px0 + pw:.1f}" fill="none" stroke="#475569" stroke-width="1.2"/>')

        if ctype == "bell":
            pts_c = []
            for k in range(33):
                u = -3.0 + 6.0 * k / 32.0
                val = math.exp(-0.5 * u * u)
                pts_c.append((px0 + (k / 32.0) * pw, py0 + ph - 3 - val * (ph - 10)))
            d_curve = "M " + " L ".join(f"{a:.1f} {b:.1f}" for a, b in pts_c)
            mid_pts = pts_c[8:25]
            d_fill = f"M {mid_pts[0][0]:.1f} {py0+ph:.1f} L " + " L ".join(f"{a:.1f} {b:.1f}" for a, b in mid_pts) + f" L {mid_pts[-1][0]:.1f} {py0+ph:.1f} Z"
            parts.append(f'<path d="{d_fill}" fill="{t_hdr}" fill-opacity="0.7"/>')
            parts.append(f'<path d="{d_curve}" fill="none" stroke="{theme["chart_colors"][0]}" stroke-width="2.0"/>')
            parts.append(f'<line x1="{mid_pts[0][0]:.1f}" y1="{py0+4:.1f}" x2="{mid_pts[0][0]:.1f}" y2="{py0+ph:.1f}" stroke="#DC2626" stroke-width="1.1" stroke-dasharray="3,2"/>')
            parts.append(f'<line x1="{mid_pts[-1][0]:.1f}" y1="{py0+4:.1f}" x2="{mid_pts[-1][0]:.1f}" y2="{py0+ph:.1f}" stroke="#DC2626" stroke-width="1.1" stroke-dasharray="3,2"/>')
        elif series:
            all_x = [float(v) for s in series for v in (s.get("x") or range(len(s.get("y") or [])))]
            all_y = [float(v) for s in series for v in (s.get("y") or [])]
            x_min, x_max = (min(all_x), max(all_x)) if all_x else (0.0, 1.0)
            y_min, y_max = (min(all_y), max(all_y)) if all_y else (0.0, 1.0)
            if x_max <= x_min:
                x_max = x_min + 1.0
            if y_max <= y_min:
                y_max = y_min + 1.0
            yp = (y_max - y_min) * 0.14
            y_lo, y_hi = y_min - yp, y_max + yp
            for si, ser in enumerate(series[:4]):
                col = str(ser.get("color") or theme["chart_colors"][si % len(theme["chart_colors"])])
                ys = [float(v) for v in (ser.get("y") or [])]
                xs = [float(v) for v in (ser.get("x") or list(range(len(ys))))]
                if ctype == "bar":
                    nb = max(1, len(ys))
                    slot = pw / nb
                    bw_bar = max(6.0, (slot * 0.70) / max(1, len(series)))
                    for bi, yv in enumerate(ys):
                        bx_i = px0 + bi * slot + slot * 0.15 + si * bw_bar
                        bh_i = max(3.0, ((yv - y_lo) / (y_hi - y_lo)) * (ph - 6))
                        parts.append(f'<rect x="{bx_i:.1f}" y="{py0 + ph - bh_i:.1f}" width="{bw_bar - 1.5:.1f}" height="{bh_i:.1f}" rx="2" fill="{col}" fill-opacity="0.85"/>')
                else:
                    pts_s = [
                        (px0 + 6 + ((xv - x_min) / (x_max - x_min)) * (pw - 12), py0 + ph - 6 - ((yv - y_lo) / (y_hi - y_lo)) * (ph - 12))
                        for xv, yv in zip(xs, ys)
                    ]
                    if ctype != "scatter" and len(pts_s) >= 2:
                        dash = ' stroke-dasharray="4.5,2.5"' if ser.get("dashed") or si == 1 else ""
                        d_s = "M " + " L ".join(f"{a:.1f} {b:.1f}" for a, b in pts_s)
                        parts.append(f'<path d="{d_s}" fill="none" stroke="{col}" stroke-width="2.1"{dash}/>')
                    if ctype == "scatter" or len(pts_s) <= 8:
                        for px_i, py_i in pts_s:
                            parts.append(f'<circle cx="{px_i:.1f}" cy="{py_i:.1f}" r="3.2" fill="{col}" stroke="#FFFFFF" stroke-width="0.9"/>')
            # Clean Y ticks
            parts.append(f'<text x="{px0 - 4:.1f}" y="{py0 + 8:.1f}" text-anchor="end" font-size="9.0" fill="{theme["muted"]}">{y_max:.1f}</text>')
            parts.append(f'<text x="{px0 - 4:.1f}" y="{py0 + ph:.1f}" text-anchor="end" font-size="9.0" fill="{theme["muted"]}">{y_min:.1f}</text>')

        if blk.get("xlabel"):
            parts.append(f'<text x="{px0 + pw/2:.1f}" y="{py0 + ph + 14:.1f}" text-anchor="middle" font-size="9.8" font-weight="600" fill="{theme["muted"]}" xml:space="preserve">{render_inline_math_svg_tspans(str(blk["xlabel"]), 9.8)}</text>')
        if blk.get("ylabel"):
            parts.append(f'<text x="{x + 11:.1f}" y="{py0 + ph/2:.1f}" text-anchor="middle" font-size="9.8" font-weight="600" fill="{theme["muted"]}" transform="rotate(-90 {x + 11:.1f} {py0 + ph/2:.1f})" xml:space="preserve">{render_inline_math_svg_tspans(str(blk["ylabel"]), 9.8)}</text>')
        if blk.get("conceptual"):
            parts.append(f'<text x="{px0 + 6:.1f}" y="{py0 + 12:.1f}" font-size="8.6" font-style="italic" fill="#94A3B8">Schematic</text>')
        if has_notes:
            nx0 = x + cw + 6.0
            ny0 = py0 + 12.0
            for nt in notes[:4]:
                for ln in wrap_text_real(str(nt), w - cw - 12.0, 10.2)[:2]:
                    parts.append(f'<text x="{nx0:.1f}" y="{ny0:.1f}" font-size="10.2" fill="{theme["ink"]}">✓ {render_inline_math_svg_tspans(ln, 10.2)}</text>')
                    ny0 += 13.5
        return

    if kind == "table_mini":
        headers = list(blk.get("headers") or [])
        rows = list(blk.get("rows") or [])
        if not headers:
            return
        ncols = len(headers)
        nrows = 1 + len(rows)
        rh_c = min(21.0, h / max(1, nrows))
        cw_c = w / max(1, ncols)
        # Header row
        parts.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{rh_c:.1f}" rx="3.5" fill="{t_hdr}" stroke="{t_bdr}" stroke-width="0.9"/>')
        for ci, hd in enumerate(headers):
            parts.append(f'<text x="{x + (ci + 0.5)*cw_c:.1f}" y="{y + rh_c*0.68:.1f}" text-anchor="middle" font-size="10.8" font-weight="700" fill="{t_txt}">{html.escape(str(hd)[:14])}</text>')
        for ri, row in enumerate(rows):
            ry_c = y + (ri + 1) * rh_c
            is_last = bool(blk.get("highlight_last", True)) and ri == len(rows) - 1
            bg_r = tones["mint"][3] if is_last else ("#FFFFFF" if ri % 2 == 0 else "#F8FAFC")
            parts.append(f'<rect x="{x:.1f}" y="{ry_c:.1f}" width="{w:.1f}" height="{rh_c:.1f}" fill="{bg_r}" stroke="#E2E8F0" stroke-width="0.7"/>')
            for ci in range(ncols):
                val = str(row[ci]) if ci < len(row) else ""
                fw = "700" if is_last else "500"
                parts.append(f'<text x="{x + (ci + 0.5)*cw_c:.1f}" y="{ry_c + rh_c*0.68:.1f}" text-anchor="middle" font-size="10.4" font-weight="{fw}" fill="{theme["ink"]}">{html.escape(val[:16])}</text>')
        return

    if kind == "illustration":
        parts.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="5" fill="#F8FAFC" stroke="{t_bdr}" stroke-width="0.9"/>')
        cap_h = 15.0 if blk.get("caption") else 0.0
        img_b64 = str(blk.get("image_b64") or "").strip()
        if img_b64:
            href = img_b64 if img_b64.startswith("data:") else f"data:image/png;base64,{img_b64}"
            parts.append(f'<image href="{href}" x="{x + 3:.1f}" y="{y + 3:.1f}" width="{w - 6:.1f}" height="{max(16, h - cap_h - 6):.1f}" preserveAspectRatio="xMidYMid meet"/>')
        else:
            # Clean schematic placeholder inviting user to bind workspace figure or click AI Paint!
            cy_p = y + (h - cap_h) / 2.0
            parts.append(f'<g transform="translate({x + w/2 - 14:.1f},{cy_p - 18:.1f}) scale(1.15)">{_icon_svg_inner("vision", t_bdr)}</g>')
            parts.append(f'<text x="{x + w/2:.1f}" y="{cy_p + 18:.1f}" text-anchor="middle" font-size="8.6" fill="{theme["muted"]}">点击绑定论文真图 / AI 生图</text>')
        if blk.get("caption"):
            parts.append(f'<text x="{x + w/2:.1f}" y="{y + h - 4:.1f}" text-anchor="middle" font-size="8.6" font-weight="600" fill="{t_txt}">{html.escape(str(blk["caption"]))}</text>')
        return


def render_framework_svg(blueprint: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    """Compute asymmetric mosaic layout and render publication SVG + updated blueprint with exact x,y,w,h."""
    bp = compute_framework_layout(blueprint)
    theme = resolve_framework_theme(bp)
    W, H = int(bp["width"]), int(bp["height"])
    base_fs = float(bp.get("font_size", 12.0))

    parts: list[str] = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" style="background:{theme["bg"]};font-family:\'Segoe UI\',\'Microsoft YaHei\',\'Inter\',sans-serif;">',
        "<defs>",
        f'<marker id="fw-arrow" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="6.2" markerHeight="6.2" orient="auto-start-reverse">'
        f'<path d="M 0 1.2 L 9.2 5 L 0 8.8 z" fill="{theme["arrow"]}"/></marker>',
        f'<marker id="fw-arrow-accent" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="6.5" markerHeight="6.5" orient="auto-start-reverse">'
        f'<path d="M 0 1.2 L 9.2 5 L 0 8.8 z" fill="{theme["badge_bg"]}"/></marker>',
        "</defs>",
        f'<rect x="0" y="0" width="{W}" height="{H}" fill="{theme["bg"]}"/>',
    ]

    # Optional Global Title Banner (OFF by default per Skill rule; user-toggleable for slides)
    if bp.get("show_title_banner") and bp.get("title"):
        parts.append(f'<rect x="16" y="12" width="{W - 32}" height="50" rx="10" fill="{theme["banner_bg"]}"/>')
        sub = str(bp.get("subtitle") or "")
        ty = 34.0 if sub else 43.0
        parts.append(f'<text x="{W/2:.1f}" y="{ty:.1f}" text-anchor="middle" font-size="18.5" font-weight="700" fill="{theme["banner_fg"]}">{html.escape(str(bp["title"]))}</text>')
        if sub:
            parts.append(f'<text x="{W/2:.1f}" y="53.5" text-anchor="middle" font-size="11.2" fill="#E2E8F0">{html.escape(sub)}</text>')

    # Layer 1: Closed Fine-Dashed Asymmetric Regions + Coral Badge + Pastel Title Ribbon
    for reg in bp.get("regions") or []:
        rx, ry, rw, rh = float(reg["x"]), float(reg["y"]), float(reg["w"]), float(reg["h"])
        parts.append(
            f'<path d="{_rounded_rect_path(rx, ry, rw, rh, 10.0)}" '
            f'fill="{theme["region_bg"]}" stroke="{theme["region_border"]}" stroke-width="1.65" stroke-dasharray="6,4"/>'
        )
        # Badge pill + Ribbon (larger, publication-bold header hierarchy!)
        badge = str(reg.get("badge") or "Stage")
        b_w = max(68.0, measure_text_px(badge, 14.0, bold=True) + 20.0)
        parts.append(f'<rect x="{rx + 9:.1f}" y="{ry + 7:.1f}" width="{rw - 18:.1f}" height="28" rx="6.5" fill="{theme["ribbon_bg"]}"/>')
        parts.append(f'<rect x="{rx + 9:.1f}" y="{ry + 7:.1f}" width="{b_w:.1f}" height="28" rx="6.5" fill="{theme["badge_bg"]}"/>')
        parts.append(f'<text x="{rx + 9 + b_w/2:.1f}" y="{ry + 25.5:.1f}" text-anchor="middle" font-size="14.0" font-weight="700" fill="{theme["badge_fg"]}">{html.escape(badge)}</text>')
        r_title = str(reg.get("title") or "")
        avail_rt = max(80.0, rw - b_w - 30.0)
        rt_fs = 14.2
        while rt_fs > 10.5 and measure_text_px(r_title, rt_fs, bold=True) > avail_rt:
            rt_fs -= 0.5
        parts.append(f'<text x="{rx + 18 + b_w:.1f}" y="{ry + 25.8:.1f}" font-size="{rt_fs:.1f}" font-weight="700" fill="{theme["ribbon_fg"]}">{html.escape(r_title)}</text>')

        # Layer 2: Sub-Panels & Layer 3: Heterogeneous Blocks
        for pan in reg.get("panels") or []:
            px, py, pw, ph = float(pan["x"]), float(pan["y"]), float(pan["w"]), float(pan["h"])
            p_hdr, p_bdr, p_txt, _ = theme["tones"].get(str(pan.get("header_tone") or "blue"), theme["tones"]["blue"])
            parts.append(f'<rect x="{px:.1f}" y="{py:.1f}" width="{pw:.1f}" height="{ph:.1f}" rx="6.5" fill="#FFFFFF" stroke="{theme["panel_border"]}" stroke-width="1.05"/>')
            # Rounded top header bar
            parts.append(f'<rect x="{px + 1:.1f}" y="{py + 1:.1f}" width="{pw - 2:.1f}" height="24.5" rx="5.5" fill="{p_hdr}"/>')
            full_pt = f"{pan.get('code', '')}  {pan.get('title', '')}".strip()
            p_fs = 12.2
            while p_fs > 9.5 and measure_text_px(full_pt, p_fs, bold=True) > pw - 16.0:
                p_fs -= 0.4
            parts.append(f'<text x="{px + pw/2:.1f}" y="{py + 17.5:.1f}" text-anchor="middle" font-size="{p_fs:.1f}" font-weight="700" fill="{p_txt}">{html.escape(full_pt)}</text>')
            for blk in pan.get("blocks") or []:
                _render_block_svg(blk, theme, base_fs, parts)

    # Layer 4: Gutter Connectors & Compact Inline Labels (explicit triangle arrowheads for 100% fidelity!)
    for c in _compute_framework_connectors(bp):
        pts = c["points"]
        if len(pts) < 2:
            continue
        # Shorten final segment by 4px so line doesn't poke past triangle tip
        p_prev, p_end = pts[-2], pts[-1]
        seg_len = math.hypot(p_end[0] - p_prev[0], p_end[1] - p_prev[1])
        pts_draw = list(pts)
        if seg_len > 6.0:
            ux, uy = (p_end[0] - p_prev[0]) / seg_len, (p_end[1] - p_prev[1]) / seg_len
            pts_draw[-1] = (p_end[0] - ux * 4.5, p_end[1] - uy * 4.5)
        d = "M " + " L ".join(f"{a:.1f} {b:.1f}" for a, b in pts_draw)
        is_fb = c["style"] == "feedback"
        stroke_c = c["color"] or (theme["badge_bg"] if is_fb else theme["arrow"])
        dash = ' stroke-dasharray="5 3.5"' if c["style"] in ("dashed", "feedback") else ""
        parts.append(f'<path d="{d}" fill="none" stroke="{stroke_c}" stroke-width="1.9" stroke-linejoin="round"{dash}/>')
        parts.append(_svg_arrowhead(p_prev[0], p_prev[1], p_end[0], p_end[1], stroke_c, size=7.2))
        if c["label"]:
            lw_p = max(34.0, measure_text_px(c["label"], 9.5, bold=True) + 18.0)
            parts.append(f'<rect x="{c["lx"] - lw_p/2:.1f}" y="{c["ly"] - 9.0:.1f}" width="{lw_p:.1f}" height="18" rx="5" fill="#FFFFFF" stroke="#CBD5E1" stroke-width="0.85"/>')
            parts.append(f'<text x="{c["lx"]:.1f}" y="{c["ly"] + 3.2:.1f}" text-anchor="middle" font-size="9.2" font-weight="600" fill="{theme["ink"]}" xml:space="preserve">{render_inline_math_svg_tspans(c["label"], 9.2)}</text>')

    # Optional Footer Legend (OFF by default per Skill rule)
    if bp.get("show_footer_legend") and bp.get("legend_items"):
        fy = H - 48
        parts.append(f'<rect x="16" y="{fy}" width="{W - 32}" height="34" rx="7" fill="#F8FAFC" stroke="#CBD5E1" stroke-width="1.0"/>')
        txt = "   |   ".join(str(x) for x in (bp.get("legend_items") or [])[:8])
        parts.append(f'<text x="{W/2:.1f}" y="{fy + 21:.1f}" text-anchor="middle" font-size="10.0" fill="{theme["muted"]}">{render_inline_math_svg_tspans(txt, 10.0)}</text>')

    parts.append("</svg>")
    return "\n".join(parts), bp


def export_framework_pdf_bytes(blueprint: dict[str, Any]) -> bytes:
    svg_str, _ = render_framework_svg(blueprint)
    return pymupdf.open(stream=svg_str.encode("utf-8"), filetype="svg").convert_to_pdf()


def export_framework_png_bytes(blueprint: dict[str, Any], dpi: int = 600) -> bytes:
    clamped = max(120, min(1200, int(dpi)))
    pdf_doc = pymupdf.open(stream=export_framework_pdf_bytes(blueprint), filetype="pdf")
    return pdf_doc[0].get_pixmap(dpi=clamped, alpha=False).tobytes("png")


# ---------- 100% Native Editable PowerPoint (.pptx) Exporter (OMML + Charts + Tables + Shapes) ----------
def _set_pptx_dash(line: Any, val: str = "dash") -> None:
    ln = line._get_or_add_ln()
    for c in list(ln):
        if c.tag.endswith("prstDash"):
            ln.remove(c)
    ln.append(ln.makeelement(qn("a:prstDash"), {"val": val}))


def _add_pptx_block(
    slide: Any,
    blk: dict[str, Any],
    theme: dict[str, Any],
    base_fs: float,
    sx: Any,
    sy: Any,
    sw: Any,
    px_to_pt: float,
) -> None:
    kind = str(blk.get("kind") or "bullet_list")
    x, y, w, h = float(blk["x"]), float(blk["y"]), float(blk["w"]), float(blk["h"])
    tones = theme["tones"]
    t_key = str(blk.get("tone") or "blue")
    t_hdr, t_bdr, t_txt, t_soft = tones.get(t_key, tones["blue"])
    fs = base_fs

    if kind == "icon_grid":
        items = blk.get("items") or []
        if not items:
            return
        cols = max(1, min(4, int(blk.get("cols") or (3 if w >= 330 else 2 if w >= 190 else 1))))
        rows = max(1, math.ceil(len(items) / cols))
        gap = 5.0
        cw = (w - gap * (cols - 1)) / cols
        ch = (h - gap * (rows - 1)) / rows
        for idx, it in enumerate(items):
            ri, ci = divmod(idx, cols)
            cx, cy = x + ci * (cw + gap), y + ri * (ch + gap)
            _, it_bdr, it_txt, it_soft = tones.get(str(it.get("tone") or t_key), tones["blue"])
            card = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, sx(cx), sy(cy), sw(cw), sw(ch))
            card.fill.solid()
            card.fill.fore_color.rgb = RGBColor(*_hex_to_rgb(it_soft))
            card.line.color.rgb = RGBColor(*_hex_to_rgb(it_bdr))
            card.line.width = Pt(0.75)
            card.adjustments[0] = 0.14
            ico_sz = min(20.0, ch - 10.0)
            png_ico = _icon_png_bytes(str(it.get("icon") or "layers"), it_txt, 96)
            slide.shapes.add_picture(io.BytesIO(png_ico), sx(cx + 5.0), sy(cy + (ch - ico_sz) / 2.0), width=sw(ico_sz), height=sw(ico_sz))
            tf = card.text_frame
            tf.word_wrap = True
            tf.vertical_anchor = MSO_ANCHOR.MIDDLE
            tf.margin_left = sw(ico_sz + 8.0)
            tf.margin_right = sw(4.0)
            tf.margin_top = tf.margin_bottom = sw(2.0)
            p = tf.paragraphs[0]
            p.alignment = PP_ALIGN.CENTER
            append_pptx_rich_text_with_math(p, str(it.get("title") or ""), font_pt=max(6.5, min(fs - 1.2, 10.6) * px_to_pt), color_hex=it_txt, bold=True)
            if it.get("sub"):
                p2 = tf.add_paragraph()
                p2.alignment = PP_ALIGN.CENTER
                append_pptx_rich_text_with_math(p2, str(it["sub"]), font_pt=max(6.0, min(fs - 2.3, 9.0) * px_to_pt), color_hex=theme["muted"])
        return

    if kind == "flow_chain":
        steps = blk.get("steps") or []
        if not steps:
            return
        n = len(steps)
        arrow_gap = 18.0
        step_ws = [28.0 if str(s.get("shape")) == "op" else 100.0 for s in steps]
        fixed_op_w = sum(s for s in step_ws if s == 28.0)
        n_boxes = sum(1 for s in step_ws if s > 28.0)
        box_w = max(46.0, (w - fixed_op_w - arrow_gap * max(0, n - 1)) / max(1, n_boxes))
        cur_x = x
        bh = min(h - 6.0, 52.0)
        by = y + (h - bh) / 2.0
        for idx, st in enumerate(steps):
            shape = str(st.get("shape") or "box")
            sw_i = 28.0 if shape == "op" else box_w
            st_hdr, st_bdr, st_txt, st_soft = tones.get(str(st.get("tone") or "blue"), tones["blue"])
            lbl = str(st.get("label") or "")
            sub = str(st.get("sub") or "")
            badge = str(st.get("badge") or "").lower()

            if shape == "op":
                ov = slide.shapes.add_shape(MSO_SHAPE.OVAL, sx(cur_x + 0.5), sy(by + bh / 2 - 13.5), sw(27.0), sw(27.0))
                ov.fill.solid()
                ov.fill.fore_color.rgb = RGBColor(*_hex_to_rgb(st_hdr))
                ov.line.color.rgb = RGBColor(*_hex_to_rgb(st_bdr))
                ov.line.width = Pt(1.1)
                tf = ov.text_frame
                tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = Inches(0)
                tf.vertical_anchor = MSO_ANCHOR.MIDDLE
                p = tf.paragraphs[0]
                p.alignment = PP_ALIGN.CENTER
                r = p.add_run()
                r.text = lbl or "+"
                r.font.name, r.font.size, r.font.bold = "Segoe UI", Pt(max(8.0, 12.5 * px_to_pt)), True
                r.font.color.rgb = RGBColor(*_hex_to_rgb(st_txt))
            else:
                if shape == "stack":
                    for off_s in (4.0, 2.0):
                        bk = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, sx(cur_x + off_s), sy(by - off_s), sw(sw_i - 4.0), sw(bh))
                        bk.fill.solid()
                        bk.fill.fore_color.rgb = RGBColor(*_hex_to_rgb(st_soft))
                        bk.line.color.rgb = RGBColor(*_hex_to_rgb(st_bdr))
                        bk.line.width = Pt(0.75)
                        bk.adjustments[0] = 0.14
                    shp = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, sx(cur_x), sy(by), sw(sw_i - 4.0), sw(bh))
                    shp.fill.solid()
                    shp.fill.fore_color.rgb = RGBColor(*_hex_to_rgb(st_hdr))
                elif shape in ("trapezoid", "trapezoid_inv"):
                    ins = 7.0
                    pts_t = (
                        [(cur_x, by), (cur_x + sw_i, by + ins), (cur_x + sw_i, by + bh - ins), (cur_x, by + bh)]
                        if shape == "trapezoid"
                        else [(cur_x, by + ins), (cur_x + sw_i, by), (cur_x + sw_i, by + bh), (cur_x, by + bh - ins)]
                    )
                    fb = slide.shapes.build_freeform(sx(pts_t[0][0]), sy(pts_t[0][1]))
                    fb.add_line_segments([(sx(px), sy(py)) for px, py in pts_t[1:]], close=True)
                    shp = fb.convert_to_shape()
                    shp.fill.solid()
                    shp.fill.fore_color.rgb = RGBColor(*_hex_to_rgb(st_hdr))
                else:
                    shp = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, sx(cur_x), sy(by), sw(sw_i), sw(bh))
                    shp.fill.solid()
                    shp.fill.fore_color.rgb = RGBColor(*_hex_to_rgb(st_hdr if shape != "box" else st_soft))
                    shp.adjustments[0] = 0.45 if shape in ("pill", "loss") else 0.14
                    if shape == "loss":
                        _set_pptx_dash(shp.line, "dash")
                shp.line.color.rgb = RGBColor(*_hex_to_rgb(st_bdr))
                shp.line.width = Pt(1.0)
                tf = shp.text_frame
                tf.word_wrap = True
                tf.vertical_anchor = MSO_ANCHOR.MIDDLE
                tf.margin_left = tf.margin_right = sw(4.0)
                tf.margin_top = tf.margin_bottom = sw(2.0)
                p = tf.paragraphs[0]
                p.alignment = PP_ALIGN.CENTER
                append_pptx_rich_text_with_math(p, lbl, font_pt=max(6.5, min(fs - 1.2, 10.4) * px_to_pt), color_hex=st_txt, bold=True)
                if sub:
                    p2 = tf.add_paragraph()
                    p2.alignment = PP_ALIGN.CENTER
                    append_pptx_rich_text_with_math(p2, sub, font_pt=max(5.8, 8.6 * px_to_pt), color_hex=theme["muted"])
                if badge:
                    b_txt = "❄" if badge == "frozen" else ("🔥" if badge == "trainable" else badge)
                    b_bg = "#E0F2FE" if badge == "frozen" else ("#FFEDD5" if badge == "trainable" else "#FFFFFF")
                    b_fg = "#0369A1" if badge == "frozen" else ("#C2410C" if badge == "trainable" else st_txt)
                    bw_p = max(18.0, len(b_txt) * 6.5 + 8.0)
                    bp_s = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, sx(cur_x + sw_i - bw_p - 2), sy(by - 6), sw(bw_p), sw(13.5))
                    bp_s.fill.solid()
                    bp_s.fill.fore_color.rgb = RGBColor(*_hex_to_rgb(b_bg))
                    bp_s.line.color.rgb = RGBColor(*_hex_to_rgb(st_bdr))
                    bp_s.line.width = Pt(0.6)
                    bp_s.adjustments[0] = 0.45
                    btf = bp_s.text_frame
                    btf.margin_left = btf.margin_right = btf.margin_top = btf.margin_bottom = Inches(0)
                    btf.vertical_anchor = MSO_ANCHOR.MIDDLE
                    bp0 = btf.paragraphs[0]
                    bp0.alignment = PP_ALIGN.CENTER
                    br = bp0.add_run()
                    br.text = b_txt
                    br.font.name, br.font.size, br.font.bold = "Segoe UI Symbol", Pt(max(5.5, 8.0 * px_to_pt)), True
                    br.font.color.rgb = RGBColor(*_hex_to_rgb(b_fg))

            if idx < n - 1:
                ay_m = by + bh / 2.0
                fb = slide.shapes.build_freeform(sx(cur_x + sw_i + 1.5), sy(ay_m))
                fb.add_line_segments([(sx(cur_x + sw_i + arrow_gap - 2.0), sy(ay_m))], close=False)
                arr = fb.convert_to_shape()
                arr.fill.background()
                arr.line.color.rgb = RGBColor(*_hex_to_rgb(theme["arrow"]))
                arr.line.width = Pt(1.1)
                ln = arr.line._get_or_add_ln()
                ln.append(ln.makeelement(qn("a:tailEnd"), {"type": "triangle", "w": "sm", "len": "sm"}))
            cur_x += sw_i + arrow_gap
        return

    if kind == "equation_box":
        # 100% NATIVE EDITABLE POWERPOINT OMML EQUATION!
        box = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, sx(x), sy(y), sw(w), sw(h))
        box.fill.solid()
        box.fill.fore_color.rgb = RGBColor(*_hex_to_rgb(t_soft))
        box.line.color.rgb = RGBColor(*_hex_to_rgb(t_bdr))
        box.line.width = Pt(0.75)
        box.adjustments[0] = 0.10
        tf = box.text_frame
        tf.word_wrap = True
        tf.vertical_anchor = MSO_ANCHOR.MIDDLE
        tf.margin_left = tf.margin_right = sw(6.0)
        tf.margin_top = tf.margin_bottom = sw(3.0)
        first_p = True
        if blk.get("title"):
            p0 = tf.paragraphs[0]
            p0.alignment = PP_ALIGN.LEFT
            r0 = p0.add_run()
            r0.text = str(blk["title"])
            r0.font.name, r0.font.size, r0.font.bold = "Microsoft YaHei", Pt(max(6.5, 9.2 * px_to_pt)), True
            r0.font.color.rgb = RGBColor(*_hex_to_rgb(t_txt))
            first_p = False
        raw_tex = str(blk.get("latex") or "").strip()
        # If multi-line without matrix env, split into separate editable OMML equation lines
        if r"\\" in raw_tex and not re.search(r"\\begin\{(cases|pmatrix|bmatrix|matrix|aligned|align)", raw_tex):
            eq_lines = [ln.strip() for ln in raw_tex.split(r"\\") if ln.strip()]
        else:
            eq_lines = [raw_tex] if raw_tex else []
        eq_pt = max(7.0, (fs + 0.2) * px_to_pt)
        for eq_ln in eq_lines:
            p = tf.paragraphs[0] if first_p else tf.add_paragraph()
            first_p = False
            p.alignment = PP_ALIGN.CENTER
            p._p.append(latex_to_pptx_omml(eq_ln, font_pt=eq_pt, color_hex=theme["ink"], align="center"))
        return

    if kind in ("bullet_list", "checklist"):
        items = blk.get("items") or []
        numbered = bool(blk.get("numbered", False))
        is_chk = kind == "checklist"
        tb = slide.shapes.add_textbox(sx(x), sy(y), sw(w), sw(h))
        tf = tb.text_frame
        tf.word_wrap = True
        tf.margin_left = tf.margin_right = sw(2.0)
        tf.margin_top = tf.margin_bottom = sw(1.0)
        cur_fs = min(fs - 0.8, 10.8)
        while cur_fs >= 8.0:
            tot = sum(len(wrap_text_real(str(it), w - 18.0, cur_fs)) * cur_fs * 1.28 + 2.0 for it in items)
            if tot <= h + 3.0:
                break
            cur_fs -= 0.6
        pt_sz = max(6.2, cur_fs * px_to_pt)
        for idx, it in enumerate(items):
            p = tf.paragraphs[0] if idx == 0 else tf.add_paragraph()
            p.space_after = Pt(1.5)
            prefix = "✓ " if is_chk else (f"({idx + 1}) " if numbered else "• ")
            pr = p.add_run()
            pr.text = prefix
            pr.font.name, pr.font.size, pr.font.bold = "Segoe UI", Pt(pt_sz), True
            pr.font.color.rgb = RGBColor(*_hex_to_rgb(theme["check_color"] if is_chk else t_txt))
            raw_it = str(it)
            m_lead = re.match(r"^\*\*([^*]+)\*\*(.*)$", raw_it)
            if m_lead:
                append_pptx_rich_text_with_math(p, m_lead.group(1), font_pt=pt_sz, color_hex=theme["ink"], bold=True)
                append_pptx_rich_text_with_math(p, m_lead.group(2), font_pt=pt_sz, color_hex=theme["ink"], bold=False)
            else:
                append_pptx_rich_text_with_math(p, raw_it, font_pt=pt_sz, color_hex=theme["ink"], bold=False)
        return

    if kind == "metric_cards":
        items = blk.get("items") or []
        if not items:
            return
        gap = 6.0
        cw = (w - gap * (len(items) - 1)) / len(items)
        for idx, it in enumerate(items):
            cx = x + idx * (cw + gap)
            m_hdr, m_bdr, m_txt, _ = tones.get(str(it.get("tone") or "peach"), tones["peach"])
            card = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, sx(cx), sy(y), sw(cw), sw(h))
            card.fill.solid()
            card.fill.fore_color.rgb = RGBColor(*_hex_to_rgb(m_hdr))
            card.line.color.rgb = RGBColor(*_hex_to_rgb(m_bdr))
            card.line.width = Pt(0.85)
            card.adjustments[0] = 0.14
            tf = card.text_frame
            tf.word_wrap = True
            tf.vertical_anchor = MSO_ANCHOR.MIDDLE
            tf.margin_left = tf.margin_right = sw(3.0)
            tf.margin_top = tf.margin_bottom = sw(2.0)
            p1 = tf.paragraphs[0]
            p1.alignment = PP_ALIGN.CENTER
            r1 = p1.add_run()
            r1.text = str(it.get("label") or "")
            r1.font.name, r1.font.size, r1.font.bold = "Microsoft YaHei", Pt(max(6.2, 9.2 * px_to_pt)), True
            r1.font.color.rgb = RGBColor(*_hex_to_rgb(m_txt))
            p2 = tf.add_paragraph()
            p2.alignment = PP_ALIGN.CENTER
            r2 = p2.add_run()
            r2.text = str(it.get("value") or "")
            r2.font.name, r2.font.size, r2.font.bold = "Segoe UI", Pt(max(8.0, 12.8 * px_to_pt)), True
            r2.font.color.rgb = RGBColor(*_hex_to_rgb(m_txt))
            if it.get("sub"):
                p3 = tf.add_paragraph()
                p3.alignment = PP_ALIGN.CENTER
                r3 = p3.add_run()
                r3.text = str(it["sub"])
                r3.font.name, r3.font.size = "Segoe UI", Pt(max(5.5, 8.0 * px_to_pt))
                r3.font.color.rgb = RGBColor(*_hex_to_rgb(theme["muted"]))
        return

    if kind == "tensor_arch":
        bg_s = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, sx(x), sy(y), sw(w), sw(h))
        bg_s.fill.solid()
        bg_s.fill.fore_color.rgb = RGBColor(*_hex_to_rgb(t_soft))
        bg_s.line.color.rgb = RGBColor(*_hex_to_rgb(t_bdr))
        bg_s.line.width = Pt(0.75)
        bg_s.adjustments[0] = 0.08
        variant = str(blk.get("variant") or "conv_pyramid")
        labels = list(blk.get("labels") or ["C1", "C2", "C3", "C4"])
        caption = str(blk.get("caption") or "")
        draw_h = h - (16.0 if caption else 4.0)
        if variant == "token_strip":
            n_tok = max(4, min(10, len(labels) if len(labels) >= 4 else 8))
            sq = min(22.0, (w - 28.0) / n_tok - 4.0, draw_h - 16.0)
            tot_w = n_tok * sq + (n_tok - 1) * 4.5
            sx0 = x + (w - tot_w) / 2.0
            sy0 = y + (draw_h - sq) / 2.0 - 2.0
            palette_seq = [tones["blue"][0], tones["blue"][1], tones["lavender"][1], tones["mint"][1], tones["peach"][1]]
            for ti in range(n_tok):
                tx0 = sx0 + ti * (sq + 4.5)
                pruned = (ti in (n_tok - 3, n_tok - 2)) and n_tok >= 6
                fc = "#E2E8F0" if pruned else palette_seq[ti % len(palette_seq)]
                rc = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, sx(tx0), sy(sy0), sw(sq), sw(sq))
                rc.fill.solid()
                rc.fill.fore_color.rgb = RGBColor(*_hex_to_rgb(fc))
                rc.line.color.rgb = RGBColor(*_hex_to_rgb(t_txt))
                rc.line.width = Pt(0.7)
                if pruned:
                    _set_pptx_dash(rc.line, "dash")
        else:
            # Native PowerPoint 3D isometric freeform polygons!
            n_st = min(5, max(3, len(labels)))
            step_x = min(56.0, (w - 36.0) / n_st)
            sx0 = x + (w - step_x * n_st) / 2.0 + 4.0
            max_bh = max(24.0, draw_h - 18.0)
            for si in range(n_st):
                frac = 1.0 - (si * 0.17 if variant == "conv_pyramid" else 0.04 * si)
                bh_i = max(14.0, max_bh * frac)
                bw_i = max(12.0, step_x * 0.42)
                bx_i = sx0 + si * step_x
                by_i = y + (draw_h - bh_i) / 2.0 - 2.0
                dx, dy = 7.0, -5.0
                tint_f = max(0.12, 0.72 - si * 0.15)
                front = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, sx(bx_i), sy(by_i), sw(bw_i), sw(bh_i))
                front.fill.solid()
                front.fill.fore_color.rgb = RGBColor(*_hex_to_rgb(_tint(t_txt, tint_f)))
                front.line.color.rgb = RGBColor(*_hex_to_rgb(t_txt))
                front.line.width = Pt(0.8)
                # Top & side isometric faces
                for poly_pts, tf_c in (
                    ([(bx_i, by_i), (bx_i + dx, by_i + dy), (bx_i + bw_i + dx, by_i + dy), (bx_i + bw_i, by_i)], _tint(t_txt, min(0.88, tint_f + 0.16))),
                    ([(bx_i + bw_i, by_i), (bx_i + bw_i + dx, by_i + dy), (bx_i + bw_i + dx, by_i + bh_i + dy), (bx_i + bw_i, by_i + bh_i)], _tint(t_txt, max(0.05, tint_f - 0.12))),
                ):
                    fb = slide.shapes.build_freeform(sx(poly_pts[0][0]), sy(poly_pts[0][1]))
                    fb.add_line_segments([(sx(p0), sy(p1)) for p0, p1 in poly_pts[1:]], close=True)
                    face = fb.convert_to_shape()
                    face.fill.solid()
                    face.fill.fore_color.rgb = RGBColor(*_hex_to_rgb(tf_c))
                    face.line.color.rgb = RGBColor(*_hex_to_rgb(t_txt))
                    face.line.width = Pt(0.75)
        if caption:
            tb = slide.shapes.add_textbox(sx(x + 4), sy(y + h - 15), sw(w - 8), sw(14))
            p = tb.text_frame.paragraphs[0]
            p.alignment = PP_ALIGN.CENTER
            r = p.add_run()
            r.text = caption
            r.font.name, r.font.size, r.font.bold = "Microsoft YaHei", Pt(max(5.8, 8.6 * px_to_pt)), True
            r.font.color.rgb = RGBColor(*_hex_to_rgb(t_txt))
        return

    if kind == "matrix_grid":
        rows = max(3, min(7, int(blk.get("rows") or 5)))
        cols = max(3, min(7, int(blk.get("cols") or 5)))
        vals = blk.get("values") or []
        legend = blk.get("legend") or ["High weight", "Medium", "Low"]
        notes = blk.get("notes") or []
        cell = min((h - 16.0) / rows, (w * 0.44) / cols, 15.0)
        gx0, gy0 = x + 6.0, y + (h - rows * cell) / 2.0
        for ri in range(rows):
            for ci in range(cols):
                v = float(vals[ri][ci]) if (ri < len(vals) and ci < len(vals[ri])) else (0.92 if ri == ci else (0.55 if abs(ri - ci) == 1 else 0.14))
                c_fill = _tint(t_txt, 0.15) if v >= 0.72 else (_tint(t_bdr, 0.35) if v >= 0.38 else "#F1F5F9")
                rc = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, sx(gx0 + ci * cell), sy(gy0 + ri * cell), sw(cell - 1), sw(cell - 1))
                rc.fill.solid()
                rc.fill.fore_color.rgb = RGBColor(*_hex_to_rgb(c_fill))
                rc.line.color.rgb = RGBColor(0xCB, 0xD5, 0xE1)
                rc.line.width = Pt(0.5)
        lx0 = gx0 + cols * cell + 10.0
        tb = slide.shapes.add_textbox(sx(lx0), sy(y + 4), sw(max(40.0, w - (lx0 - x) - 4)), sw(h - 8))
        tf = tb.text_frame
        tf.word_wrap = True
        first_p = True
        if blk.get("title"):
            p0 = tf.paragraphs[0]
            first_p = False
            r0 = p0.add_run()
            r0.text = str(blk["title"])
            r0.font.name, r0.font.size, r0.font.bold = "Microsoft YaHei", Pt(max(6.2, 9.4 * px_to_pt)), True
            r0.font.color.rgb = RGBColor(*_hex_to_rgb(t_txt))
        for lg in (legend[:3] + [f"• {n}" for n in notes[:2]]):
            p = tf.paragraphs[0] if first_p else tf.add_paragraph()
            first_p = False
            append_pptx_rich_text_with_math(p, str(lg), font_pt=max(5.8, 8.4 * px_to_pt), color_hex=theme["ink"])
        return

    if kind == "mini_graph":
        gnodes = blk.get("nodes") or []
        gedges = blk.get("edges") or []
        notes = blk.get("notes") or []
        has_notes = bool(notes) and w >= 260
        gw = w * (0.50 if has_notes else 0.96)
        gx0, gy0, gh = x + 4.0, y + 4.0, h - 8.0
        bg_g = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, sx(gx0), sy(gy0), sw(gw), sw(gh))
        bg_g.fill.solid()
        bg_g.fill.fore_color.rgb = RGBColor(*_hex_to_rgb(t_soft))
        bg_g.line.color.rgb = RGBColor(*_hex_to_rgb(t_bdr))
        bg_g.line.width = Pt(0.7)
        nmap: dict[str, tuple[float, float]] = {}
        for gn in gnodes:
            nx = gx0 + 16.0 + max(0.0, min(1.0, float(gn.get("x", 0.5)))) * max(20.0, gw - 32.0)
            ny = gy0 + 14.0 + max(0.0, min(1.0, float(gn.get("y", 0.5)))) * max(20.0, gh - 28.0)
            nmap[str(gn["id"])] = (nx, ny)
        for ge in gedges:
            u, v = str(ge.get("from", "")), str(ge.get("to", ""))
            if u in nmap and v in nmap:
                (x1, y1), (x2, y2) = nmap[u], nmap[v]
                fb = slide.shapes.build_freeform(sx(x1), sy(y1))
                fb.add_line_segments([(sx(x2), sy(y2))], close=False)
                el = fb.convert_to_shape()
                el.fill.background()
                el.line.color.rgb = RGBColor(*_hex_to_rgb("#DC2626" if ge.get("dashed") else theme["arrow"]))
                el.line.width = Pt(1.0)
                if ge.get("dashed"):
                    _set_pptx_dash(el.line, "dash")
        for gn in gnodes:
            nx, ny = nmap[str(gn["id"])]
            nh, nb, nt, _ = tones.get(str(gn.get("tone") or "blue"), tones["blue"])
            ov = slide.shapes.add_shape(MSO_SHAPE.OVAL, sx(nx - 9.5), sy(ny - 9.5), sw(19.0), sw(19.0))
            ov.fill.solid()
            ov.fill.fore_color.rgb = RGBColor(*_hex_to_rgb(nh))
            ov.line.color.rgb = RGBColor(*_hex_to_rgb(nb))
            ov.line.width = Pt(1.0)
            tf = ov.text_frame
            tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = Inches(0)
            tf.vertical_anchor = MSO_ANCHOR.MIDDLE
            p = tf.paragraphs[0]
            p.alignment = PP_ALIGN.CENTER
            r = p.add_run()
            r.text = str(gn.get("label") or "")[:6]
            r.font.name, r.font.size, r.font.bold = "Segoe UI", Pt(max(5.2, 7.6 * px_to_pt)), True
            r.font.color.rgb = RGBColor(*_hex_to_rgb(nt))
        if has_notes:
            tb = slide.shapes.add_textbox(sx(gx0 + gw + 6), sy(y + 4), sw(max(40.0, w - gw - 12)), sw(h - 8))
            tf = tb.text_frame
            tf.word_wrap = True
            for i, nt in enumerate(notes[:4]):
                p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
                append_pptx_rich_text_with_math(p, f"• {nt}", font_pt=max(5.8, 8.4 * px_to_pt), color_hex=theme["ink"])
        return

    if kind == "mini_chart":
        # 100% NATIVE EDITABLE POWERPOINT CHART (users can right-click -> Edit Data!)
        ctype = str(blk.get("chart_type") or "line")
        series = blk.get("series") or []
        notes = blk.get("notes") or []
        has_notes = bool(notes) and w >= 290
        cw = w * (0.62 if has_notes else 0.98)
        try:
            if ctype == "bar" and series:
                cdata = CategoryChartData()
                ys0 = series[0].get("y") or [1, 2, 3]
                xs0 = series[0].get("x") or [f"M{i+1}" for i in range(len(ys0))]
                cdata.categories = [str(v) for v in xs0]
                for si, ser in enumerate(series[:4]):
                    cdata.add_series(str(ser.get("name") or f"S{si+1}"), [float(v) for v in (ser.get("y") or [])])
                ch_shp = slide.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED, sx(x), sy(y), sw(cw), sw(h), cdata)
            else:
                xy = XyChartData()
                if ctype == "bell":
                    s_xy = xy.add_series(str(blk.get("title") or "Envelope"))
                    for k in range(21):
                        u = -3.0 + 6.0 * k / 20.0
                        s_xy.add_data_point(round(u, 2), round(math.exp(-0.5 * u * u), 4))
                    xl_t = XL_CHART_TYPE.XY_SCATTER_SMOOTH_NO_MARKERS
                else:
                    for si, ser in enumerate(series[:4] or [{"name": "Ours", "x": [1, 2, 3, 4], "y": [72, 81, 86, 89]}]):
                        s_xy = xy.add_series(str(ser.get("name") or f"S{si+1}"))
                        ys = [float(v) for v in (ser.get("y") or [])]
                        xs = [float(v) for v in (ser.get("x") or list(range(len(ys))))]
                        for xv, yv in zip(xs, ys):
                            s_xy.add_data_point(xv, yv)
                    xl_t = XL_CHART_TYPE.XY_SCATTER if ctype == "scatter" else XL_CHART_TYPE.XY_SCATTER_LINES_NO_MARKERS
                ch_shp = slide.shapes.add_chart(xl_t, sx(x), sy(y), sw(cw), sw(h), xy)

            ch = ch_shp.chart
            ch.has_title = bool(blk.get("title"))
            if blk.get("title"):
                ch.chart_title.text_frame.text = str(blk["title"])
                for p in ch.chart_title.text_frame.paragraphs:
                    p.font.size = Pt(max(6.5, 9.0 * px_to_pt))
                    p.font.bold = True
            ch.has_legend = len(series) > 1
            if ch.has_legend:
                ch.legend.position = XL_LEGEND_POSITION.TOP
                ch.legend.include_in_layout = False
                ch.legend.font.size = Pt(max(5.5, 7.5 * px_to_pt))
            for si, ser_obj in enumerate(ch.series):
                col_hex = str((series[si].get("color") if si < len(series) else "") or theme["chart_colors"][si % len(theme["chart_colors"])])
                rgb = RGBColor(*_hex_to_rgb(col_hex))
                if ctype == "bar":
                    ser_obj.format.fill.solid()
                    ser_obj.format.fill.fore_color.rgb = rgb
                else:
                    ser_obj.format.line.color.rgb = rgb
                    ser_obj.format.line.width = Pt(1.4)
                    if ctype == "scatter":
                        ser_obj.marker.style = XL_MARKER_STYLE.CIRCLE
                        ser_obj.marker.size = 5
            for axis_attr in ("value_axis", "category_axis"):
                ax_o = getattr(ch, axis_attr, None)
                if ax_o is not None:
                    ax_o.tick_labels.font.size = Pt(max(5.2, 7.2 * px_to_pt))
        except Exception:
            pass
        if has_notes:
            tb = slide.shapes.add_textbox(sx(x + cw + 4), sy(y + 6), sw(max(40.0, w - cw - 8)), sw(h - 10))
            tf = tb.text_frame
            tf.word_wrap = True
            for i, nt in enumerate(notes[:4]):
                p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
                append_pptx_rich_text_with_math(p, f"✓ {nt}", font_pt=max(5.8, 8.4 * px_to_pt), color_hex=theme["ink"])
        return

    if kind == "table_mini":
        # 100% NATIVE EDITABLE POWERPOINT TABLE!
        headers = list(blk.get("headers") or [])
        rows = list(blk.get("rows") or [])
        if not headers:
            return
        ncols = len(headers)
        nrows = 1 + len(rows)
        t_shp = slide.shapes.add_table(nrows, ncols, sx(x), sy(y), sw(w), sw(h))
        tbl = t_shp.table
        for ci, hd in enumerate(headers):
            cell = tbl.cell(0, ci)
            cell.fill.solid()
            cell.fill.fore_color.rgb = RGBColor(*_hex_to_rgb(t_hdr))
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            p = cell.text_frame.paragraphs[0]
            p.alignment = PP_ALIGN.CENTER
            r = p.add_run()
            r.text = str(hd)
            r.font.name, r.font.size, r.font.bold = "Microsoft YaHei", Pt(max(5.8, 8.5 * px_to_pt)), True
            r.font.color.rgb = RGBColor(*_hex_to_rgb(t_txt))
        for ri, row in enumerate(rows):
            is_last = bool(blk.get("highlight_last", True)) and ri == len(rows) - 1
            bg_r = tones["mint"][3] if is_last else ("#FFFFFF" if ri % 2 == 0 else "#F8FAFC")
            for ci in range(ncols):
                cell = tbl.cell(ri + 1, ci)
                cell.fill.solid()
                cell.fill.fore_color.rgb = RGBColor(*_hex_to_rgb(bg_r))
                cell.vertical_anchor = MSO_ANCHOR.MIDDLE
                p = cell.text_frame.paragraphs[0]
                p.alignment = PP_ALIGN.CENTER
                r = p.add_run()
                r.text = str(row[ci]) if ci < len(row) else ""
                r.font.name, r.font.size, r.font.bold = "Segoe UI", Pt(max(5.6, 8.2 * px_to_pt)), is_last
                r.font.color.rgb = RGBColor(*_hex_to_rgb(theme["ink"]))
        return

    if kind == "illustration":
        frame = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, sx(x), sy(y), sw(w), sw(h))
        frame.fill.solid()
        frame.fill.fore_color.rgb = RGBColor(0xF8, 0xFA, 0xFC)
        frame.line.color.rgb = RGBColor(*_hex_to_rgb(t_bdr))
        frame.line.width = Pt(0.75)
        cap_h = 15.0 if blk.get("caption") else 0.0
        img_b64 = str(blk.get("image_b64") or "").strip()
        if img_b64:
            raw_b64 = img_b64.split(",", 1)[-1]
            try:
                img_bytes = base64.b64decode(raw_b64)
                im = Image.open(io.BytesIO(img_bytes))
                iw, ih = im.size
                avail_w_i, avail_h_i = max(10.0, w - 6.0), max(10.0, h - cap_h - 6.0)
                sc_i = min(avail_w_i / max(1, iw), avail_h_i / max(1, ih))
                dw_i, dh_i = iw * sc_i, ih * sc_i
                slide.shapes.add_picture(
                    io.BytesIO(img_bytes),
                    sx(x + (w - dw_i) / 2.0),
                    sy(y + 3.0 + (avail_h_i - dh_i) / 2.0),
                    width=sw(dw_i),
                    height=sw(dh_i),
                )
            except Exception:
                pass
        if blk.get("caption"):
            tb = slide.shapes.add_textbox(sx(x + 4), sy(y + h - 15), sw(w - 8), sw(14))
            p = tb.text_frame.paragraphs[0]
            p.alignment = PP_ALIGN.CENTER
            r = p.add_run()
            r.text = str(blk["caption"])
            r.font.name, r.font.size, r.font.bold = "Microsoft YaHei", Pt(max(5.8, 8.4 * px_to_pt)), True
            r.font.color.rgb = RGBColor(*_hex_to_rgb(t_txt))
        return


def export_framework_pptx_bytes(blueprint: dict[str, Any]) -> bytes:
    """Export 100% Native Editable PowerPoint (.pptx) with OMML equations, native charts, tables, and shapes."""
    bp = compute_framework_layout(blueprint)
    theme = resolve_framework_theme(bp)
    W, H = float(bp["width"]), float(bp["height"])
    base_fs = float(bp.get("font_size", 12.0))

    prs = Presentation()
    # Match 4:3 (13.333 x 10.0 in) or 16:9 (13.333 x 7.5 in) seamlessly!
    if W / max(1.0, H) < 1.55:
        prs.slide_width, prs.slide_height = Inches(13.333), Inches(9.75)
        scale = min(12.8 / W, 9.35 / H)
    else:
        prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
        scale = min(12.8 / W, 7.15 / H)
    ox = (prs.slide_width.inches - W * scale) / 2.0
    oy = (prs.slide_height.inches - H * scale) / 2.0
    px_to_pt = scale * 72.0

    sx = lambda v: Inches(ox + v * scale)
    sy = lambda v: Inches(oy + v * scale)
    sw = lambda v: Inches(v * scale)

    slide = prs.slides.add_slide(prs.slide_layouts[6])

    # Optional Global Title Banner
    if bp.get("show_title_banner") and bp.get("title"):
        bn = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, sx(16), sy(12), sw(W - 32), sw(50))
        bn.fill.solid()
        bn.fill.fore_color.rgb = RGBColor(*_hex_to_rgb(theme["banner_bg"]))
        bn.line.fill.background()
        bn.adjustments[0] = 0.2
        tf = bn.text_frame
        tf.vertical_anchor = MSO_ANCHOR.MIDDLE
        p = tf.paragraphs[0]
        p.alignment = PP_ALIGN.CENTER
        r = p.add_run()
        r.text = str(bp["title"])
        r.font.name, r.font.size, r.font.bold = "Microsoft YaHei", Pt(17.5 * px_to_pt), True
        r.font.color.rgb = RGBColor(*_hex_to_rgb(theme["banner_fg"]))
        if bp.get("subtitle"):
            p2 = tf.add_paragraph()
            p2.alignment = PP_ALIGN.CENTER
            r2 = p2.add_run()
            r2.text = str(bp["subtitle"])
            r2.font.name, r2.font.size = "Microsoft YaHei", Pt(10.8 * px_to_pt)
            r2.font.color.rgb = RGBColor(0xE2, 0xE8, 0xF0)

    # Layer 1: Regions
    for reg in bp.get("regions") or []:
        rx, ry, rw, rh = float(reg["x"]), float(reg["y"]), float(reg["w"]), float(reg["h"])
        r_shp = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, sx(rx), sy(ry), sw(rw), sw(rh))
        r_shp.fill.solid()
        r_shp.fill.fore_color.rgb = RGBColor(*_hex_to_rgb(theme["region_bg"]))
        r_shp.line.color.rgb = RGBColor(*_hex_to_rgb(theme["region_border"]))
        r_shp.line.width = Pt(1.25)
        _set_pptx_dash(r_shp.line, "dash")
        r_shp.adjustments[0] = min(0.08, 10.0 / max(1.0, min(rw, rh)))

        # Header Ribbon
        badge = str(reg.get("badge") or "Stage")
        b_w = max(56.0, measure_text_px(badge, 12.0, bold=True) + 18.0)
        rib = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, sx(rx + 10), sy(ry + 7), sw(rw - 20), sw(24))
        rib.fill.solid()
        rib.fill.fore_color.rgb = RGBColor(*_hex_to_rgb(theme["ribbon_bg"]))
        rib.line.fill.background()
        rib.adjustments[0] = 0.25
        rtf = rib.text_frame
        rtf.margin_left = sw(b_w + 8.0)
        rtf.margin_right = sw(6.0)
        rtf.margin_top = rtf.margin_bottom = Inches(0)
        rtf.vertical_anchor = MSO_ANCHOR.MIDDLE
        rp = rtf.paragraphs[0]
        rr = rp.add_run()
        rr.text = str(reg.get("title") or "")
        rr.font.name, rr.font.size, rr.font.bold = "Microsoft YaHei", Pt(max(7.5, 11.8 * px_to_pt)), True
        rr.font.color.rgb = RGBColor(*_hex_to_rgb(theme["ribbon_fg"]))

        # Coral/Accent Badge Pill
        bdg = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, sx(rx + 10), sy(ry + 7), sw(b_w), sw(24))
        bdg.fill.solid()
        bdg.fill.fore_color.rgb = RGBColor(*_hex_to_rgb(theme["badge_bg"]))
        bdg.line.fill.background()
        bdg.adjustments[0] = 0.25
        btf = bdg.text_frame
        btf.margin_left = btf.margin_right = btf.margin_top = btf.margin_bottom = Inches(0)
        btf.vertical_anchor = MSO_ANCHOR.MIDDLE
        bp0 = btf.paragraphs[0]
        bp0.alignment = PP_ALIGN.CENTER
        br = bp0.add_run()
        br.text = badge
        br.font.name, br.font.size, br.font.bold = "Microsoft YaHei", Pt(max(7.5, 11.6 * px_to_pt)), True
        br.font.color.rgb = RGBColor(*_hex_to_rgb(theme["badge_fg"]))

        # Layer 2: Sub-Panels & Layer 3: Blocks
        for pan in reg.get("panels") or []:
            px, py, pw, ph = float(pan["x"]), float(pan["y"]), float(pan["w"]), float(pan["h"])
            p_hdr, _, p_txt, _ = theme["tones"].get(str(pan.get("header_tone") or "blue"), theme["tones"]["blue"])
            p_shp = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, sx(px), sy(py), sw(pw), sw(ph))
            p_shp.fill.solid()
            p_shp.fill.fore_color.rgb = RGBColor(255, 255, 255)
            p_shp.line.color.rgb = RGBColor(*_hex_to_rgb(theme["panel_border"]))
            p_shp.line.width = Pt(0.8)
            p_shp.adjustments[0] = min(0.08, 6.5 / max(1.0, min(pw, ph)))

            ph_shp = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, sx(px + 1), sy(py + 1), sw(pw - 2), sw(21.5))
            ph_shp.fill.solid()
            ph_shp.fill.fore_color.rgb = RGBColor(*_hex_to_rgb(p_hdr))
            ph_shp.line.fill.background()
            ph_shp.adjustments[0] = 0.22
            ptf = ph_shp.text_frame
            ptf.margin_left = ptf.margin_right = sw(4.0)
            ptf.margin_top = ptf.margin_bottom = Inches(0)
            ptf.vertical_anchor = MSO_ANCHOR.MIDDLE
            pp0 = ptf.paragraphs[0]
            pp0.alignment = PP_ALIGN.CENTER
            pr0 = pp0.add_run()
            pr0.text = f"{pan.get('code', '')}  {pan.get('title', '')}".strip()
            pr0.font.name, pr0.font.size, pr0.font.bold = "Microsoft YaHei", Pt(max(6.8, 10.2 * px_to_pt)), True
            pr0.font.color.rgb = RGBColor(*_hex_to_rgb(p_txt))

            for blk in pan.get("blocks") or []:
                _add_pptx_block(slide, blk, theme, base_fs, sx, sy, sw, px_to_pt)

    # Layer 4: Gutter Connectors
    for c in _compute_framework_connectors(bp):
        pts = c["points"]
        if len(pts) < 2:
            continue
        fb = slide.shapes.build_freeform(sx(pts[0][0]), sy(pts[0][1]))
        fb.add_line_segments([(sx(a), sy(b)) for a, b in pts[1:]], close=False)
        ln_shp = fb.convert_to_shape()
        ln_shp.fill.background()
        is_fb = c["style"] == "feedback"
        sc = c["color"] or (theme["badge_bg"] if is_fb else theme["arrow"])
        ln_shp.line.color.rgb = RGBColor(*_hex_to_rgb(sc))
        ln_shp.line.width = Pt(1.4)
        if c["style"] in ("dashed", "feedback"):
            _set_pptx_dash(ln_shp.line, "dash")
        ln = ln_shp.line._get_or_add_ln()
        ln.append(ln.makeelement(qn("a:tailEnd"), {"type": "triangle", "w": "med", "len": "med"}))
        if c["label"]:
            lw_p = max(28.0, measure_text_px(c["label"], 9.2, bold=True) + 10.0)
            pl = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, sx(c["lx"] - lw_p / 2), sy(c["ly"] - 8.5), sw(lw_p), sw(17))
            pl.fill.solid()
            pl.fill.fore_color.rgb = RGBColor(255, 255, 255)
            pl.line.color.rgb = RGBColor(0xCB, 0xD5, 0xE1)
            pl.line.width = Pt(0.65)
            pl.adjustments[0] = 0.28
            tf = pl.text_frame
            tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = Inches(0)
            tf.vertical_anchor = MSO_ANCHOR.MIDDLE
            p = tf.paragraphs[0]
            p.alignment = PP_ALIGN.CENTER
            append_pptx_rich_text_with_math(p, c["label"], font_pt=max(5.8, 8.6 * px_to_pt), color_hex=theme["ink"], bold=True)

    buf = io.BytesIO()
    prs.save(buf)
    return buf.getvalue()


# ---------- Showcase Deep Learning Asymmetric Framework Templates ----------
FRAMEWORK_TEMPLATES: dict[str, dict[str, Any]] = {
    "multimodal_vlm_mosaic": {
        "schema_version": "framework_v3",
        "title": "HierAttn-Net: Adaptive Cross-Scale Multimodal Token Routing",
        "subtitle": "Multi-Scale Perception · Query-Conditioned Saliency Routing · Residual Context Merging · Efficient VLM",
        "show_title_banner": False,
        "show_footer_legend": False,
        "venue_theme": "SCI Pastel Mosaic",
        "aspect": "4:3",
        "width": 1080,
        "height": 700,
        "layout_preset": "left1_right3",
        "font_size": 14.0,
        "regions": [
            {
                "id": "r1",
                "badge": "Stage 1",
                "title": "Multimodal Perception & Tokenization",
                "weight": 1.35,
                "panels": [
                    {
                        "id": "p1_1",
                        "code": "1.1",
                        "title": "Multi-Source Visual & Text Inputs",
                        "header_tone": "blue",
                        "blocks": [
                            {
                                "id": "b1_1",
                                "kind": "icon_grid",
                                "cols": 2,
                                "items": [
                                    {"icon": "vision", "title": "High-Res Image", "sub": "$I \\in \\mathbb{R}^{H\\times W\\times 3}$", "tone": "blue"},
                                    {"icon": "patch_grid", "title": "ViT Patchify", "sub": "16×16 Patches", "tone": "lavender"},
                                    {"icon": "text", "title": "Text Prompt", "sub": "Query $q \\in \\mathbb{R}^D$", "tone": "peach"},
                                    {"icon": "cnn", "title": "Multi-Scale", "sub": "4-Stage Pyramid", "tone": "mint"},
                                ],
                            },
                        ],
                    },
                    {
                        "id": "p1_2",
                        "code": "1.2",
                        "title": "Hierarchical Feature Extraction",
                        "header_tone": "lavender",
                        "blocks": [
                            {
                                "id": "b1_2",
                                "kind": "tensor_arch",
                                "variant": "conv_pyramid",
                                "caption": "Multi-Scale Visual Tokens $\\mathbf{X} \\in \\mathbb{R}^{N\\times D}$",
                                "labels": ["H/4", "H/8", "H/16", "H/32"],
                                "tone": "lavender",
                            },
                            {
                                "id": "b1_3",
                                "kind": "bullet_list",
                                "numbered": True,
                                "items": [
                                    "**Frozen Vision Backbone:** CLIP-ViT-L/14 extracts dense multi-layer spatial tokens.",
                                    "**Text Conditioning:** Instruction query $\\mathbf{q}$ projected via linear adapter.",
                                ],
                            },
                        ],
                    },
                    {
                        "id": "p1_3",
                        "code": "1.3",
                        "title": "Cross-Modal Interaction & Stage Output",
                        "header_tone": "mint",
                        "blocks": [
                            {
                                "id": "b1_4",
                                "kind": "mini_graph",
                                "title": "Query–Patch Alignment",
                                "nodes": [
                                    {"id": "v1", "label": "P1", "x": 0.16, "y": 0.22, "tone": "blue"},
                                    {"id": "v2", "label": "P2", "x": 0.16, "y": 0.52, "tone": "blue"},
                                    {"id": "v3", "label": "P3", "x": 0.16, "y": 0.82, "tone": "blue"},
                                    {"id": "q", "label": "q", "x": 0.82, "y": 0.52, "tone": "peach"},
                                ],
                                "edges": [
                                    {"from": "v1", "to": "q", "dashed": False},
                                    {"from": "v2", "to": "q", "dashed": False},
                                    {"from": "v3", "to": "q", "dashed": True},
                                ],
                                "notes": ["Dense tokens $X \\in \\mathbb{R}^{N\\times D}$", "Query $q$ attends salient patches", "Redundant background flagged"],
                                "tone": "mint",
                            },
                            {
                                "id": "b1_5",
                                "kind": "checklist",
                                "items": [
                                    "Multi-scale visual matrix $X \\in \\mathbb{R}^{N\\times D}$",
                                    "Aligned query embedding $q \\in \\mathbb{R}^D$",
                                ],
                            },
                        ],
                    },
                ],
            },
            {
                "id": "r2",
                "badge": "Stage 2",
                "title": "Cross-Scale Importance Estimator (CSIE)",
                "weight": 1.15,
                "panels": [
                    {
                        "id": "p2_1",
                        "code": "2.1",
                        "title": "Query-Guided Token Scoring Pipeline",
                        "header_tone": "blue",
                        "row": 0,
                        "blocks": [
                            {
                                "id": "b2_2",
                                "kind": "flow_chain",
                                "steps": [
                                    {"label": "$X$", "sub": "$N\\times D$", "shape": "box", "tone": "neutral"},
                                    {"label": "Proj $W_k$", "sub": "Linear", "shape": "trapezoid", "tone": "blue", "badge": "trainable"},
                                    {"label": "⊗", "sub": "", "shape": "op", "tone": "lavender"},
                                    {"label": "Top-K Gate", "sub": "Budget $\\rho$", "shape": "pill", "tone": "peach"},
                                ],
                            },
                            {
                                "id": "b2_1",
                                "kind": "bullet_list",
                                "numbered": False,
                                "items": [
                                    "**Saliency Scoring (Eq. 1):** Combines query–key cross-attention with intrinsic visual MLP score.",
                                    "**Adaptive Budget Gate:** Retains fine-grained tokens $X_{\\mathcal{R}}$ and routes background to RSM.",
                                ],
                            },
                        ],
                    },
                    {
                        "id": "p2_2",
                        "code": "2.2",
                        "title": "Spatial Saliency Heatmap",
                        "header_tone": "lavender",
                        "row": 0,
                        "blocks": [
                            {
                                "id": "b2_3",
                                "kind": "matrix_grid",
                                "title": "Token Saliency Grid",
                                "rows": 5,
                                "cols": 5,
                                "values": [
                                    [0.12, 0.25, 0.85, 0.22, 0.10],
                                    [0.18, 0.78, 0.96, 0.80, 0.15],
                                    [0.20, 0.88, 0.95, 0.74, 0.18],
                                    [0.14, 0.42, 0.50, 0.32, 0.12],
                                    [0.09, 0.15, 0.22, 0.14, 0.08],
                                ],
                                "legend": ["Retained $R$", "Boundary", "Pruned $P$"],
                                "notes": ["Adaptive $\\tau$ gating", "Fine text preserved"],
                                "tone": "lavender",
                            },
                        ],
                    },
                ],
            },
            {
                "id": "r3",
                "badge": "Stage 3",
                "title": "Residual Semantic Merger (RSM)",
                "weight": 0.95,
                "panels": [
                    {
                        "id": "p3_1",
                        "code": "3.1",
                        "title": "Context-Preserving Token Compression",
                        "header_tone": "peach",
                        "row": 0,
                        "blocks": [
                            {
                                "id": "b3_2",
                                "kind": "tensor_arch",
                                "variant": "token_strip",
                                "caption": "Compact Sequence $[X_{\\mathcal{R}} ; Z]$, $|\\mathcal{R}|+M \\ll N$",
                                "labels": ["R1", "R2", "R3", "R4", "Z1", "Z2", "P-", "P-"],
                                "tone": "mint",
                            },
                            {
                                "id": "b3_1",
                                "kind": "checklist",
                                "items": [
                                    "Saliency-weighted pooling merges pruned background into $M$ summary tokens $Z$",
                                    "Preserves global scene layout with 41% fewer visual tokens",
                                ],
                            },
                        ],
                    },
                ],
            },
            {
                "id": "r4",
                "badge": "Stage 4",
                "title": "Multimodal LLM Fusion, Training Objective & Empirical Validation",
                "weight": 1.25,
                "panels": [
                    {
                        "id": "p4_1",
                        "code": "4.1",
                        "title": "VLM Backbone & Loss Objective",
                        "header_tone": "blue",
                        "row": 0,
                        "blocks": [
                            {
                                "id": "b4_1",
                                "kind": "flow_chain",
                                "steps": [
                                    {"label": "$[X_{\\mathcal{R}};Z]$", "sub": "Visual", "shape": "box", "tone": "mint"},
                                    {"label": "LLM Backbone", "sub": "×32 Layers", "shape": "stack", "tone": "blue", "badge": "frozen"},
                                    {"label": "LoRA Head", "sub": "Rank 16", "shape": "box", "tone": "lavender", "badge": "trainable"},
                                    {"label": "$\\mathcal{L}_{\\text{total}}$", "sub": "CE + Budget", "shape": "loss", "tone": "peach"},
                                ],
                            },
                            {
                                "id": "b4_2",
                                "kind": "equation_box",
                                "title": "Joint Objective (Eq. 3)",
                                "latex": r"\mathcal{L}_{\text{total}} = \mathcal{L}_{\text{AR}} + \lambda_{\text{b}}\,(\bar{s} - \rho)^2",
                                "tone": "blue",
                            },
                        ],
                    },
                    {
                        "id": "p4_2",
                        "code": "4.2",
                        "title": "Efficiency–Accuracy Pareto Frontier",
                        "header_tone": "lavender",
                        "row": 0,
                        "blocks": [
                            {
                                "id": "b4_3",
                                "kind": "mini_chart",
                                "chart_type": "line",
                                "title": "DocVQA vs. Visual Tokens",
                                "xlabel": "Token Ratio (%)",
                                "ylabel": "Score (%)",
                                "series": [
                                    {"name": "HierAttn (Ours)", "x": [25, 40, 60, 80, 100], "y": [83.2, 86.8, 88.4, 88.9, 89.0], "color": "#2563EB"},
                                    {"name": "Uniform Pool", "x": [25, 40, 60, 80, 100], "y": [71.5, 78.0, 83.4, 86.2, 89.0], "color": "#DC2626", "dashed": True},
                                ],
                                "tone": "lavender",
                            },
                        ],
                    },
                    {
                        "id": "p4_3",
                        "code": "4.3",
                        "title": "Ablation & Key Gains",
                        "header_tone": "mint",
                        "row": 0,
                        "blocks": [
                            {
                                "id": "b4_4",
                                "kind": "table_mini",
                                "headers": ["Variant", "DocVQA", "ChartQA", "FLOPs"],
                                "rows": [
                                    ["Baseline", "89.0", "79.4", "100%"],
                                    ["w/o RSM", "86.1", "76.8", "59%"],
                                    ["Full (Ours)", "88.4", "79.1", "59%"],
                                ],
                                "highlight_last": True,
                                "tone": "mint",
                            },
                            {
                                "id": "b4_5",
                                "kind": "metric_cards",
                                "items": [
                                    {"label": "FLOPs Cut", "value": "-41%", "sub": "1.68× Speedup", "tone": "peach"},
                                    {"label": "DocVQA", "value": "88.4%", "sub": "99.3% Retained", "tone": "mint"},
                                ],
                            },
                        ],
                    },
                ],
            },
        ],
        "connectors": [
            {"from": "r1", "to": "r2", "label": "$\\mathbf{X}, \\mathbf{q}$", "style": "main"},
            {"from": "r2", "to": "r3", "label": "Pruned $\\mathcal{P}$", "style": "main"},
            {"from": "r2", "to": "r4", "label": "Top-K $\\mathbf{X}_{\\mathcal{R}}$", "style": "main"},
            {"from": "r3", "to": "r4", "label": "Merged $\\mathbf{Z}$", "style": "main"},
        ],
    },
    "diffusion_control_mosaic": {
        "schema_version": "framework_v3",
        "title": "Controllable Flow-Matching Diffusion with Structural Adapter",
        "show_title_banner": False,
        "show_footer_legend": False,
        "venue_theme": "CVPR Clean Slate",
        "aspect": "4:3",
        "width": 1280,
        "height": 840,
        "layout_preset": "top2_bottom1",
        "font_size": 13.0,
        "regions": [
            {
                "id": "r1",
                "badge": "Stage 1",
                "title": "Multimodal Conditioning Encoders",
                "weight": 0.92,
                "panels": [
                    {
                        "id": "p1_1",
                        "code": "1.1",
                        "title": "Conditioning Modalities",
                        "header_tone": "blue",
                        "blocks": [
                            {
                                "id": "b1_1",
                                "kind": "icon_grid",
                                "cols": 2,
                                "items": [
                                    {"icon": "text", "title": "Text Encoder", "sub": "T5-XXL + CLIP", "tone": "lavender"},
                                    {"icon": "vision", "title": "Depth / Layout", "sub": "Structural Hint", "tone": "peach"},
                                    {"icon": "cube", "title": "VAE Latent", "sub": "$z_0 \\in \\mathbb{R}^{h\\times w\\times c}$", "tone": "blue"},
                                    {"icon": "clock", "title": "Timestep $t$", "sub": "Sinusoidal Emb", "tone": "mint"},
                                ],
                            },
                        ],
                    },
                    {
                        "id": "p1_2",
                        "code": "1.2",
                        "title": "Condition Projection",
                        "header_tone": "mint",
                        "blocks": [
                            {
                                "id": "b1_2",
                                "kind": "checklist",
                                "items": [
                                    "Frozen text embeddings $\\mathbf{c}_{\\text{txt}}$ via AdaLN-Zero",
                                    "Spatial control map $\\mathbf{c}_{\\text{str}}$ aligned to latent stride",
                                ],
                            },
                        ],
                    },
                ],
            },
            {
                "id": "r2",
                "badge": "Stage 2",
                "title": "Rectified Flow Matching & Zero-Conv Structural Adapter",
                "weight": 1.18,
                "panels": [
                    {
                        "id": "p2_1",
                        "code": "2.1",
                        "title": "Velocity Field Objective",
                        "header_tone": "lavender",
                        "blocks": [
                            {
                                "id": "b2_1",
                                "kind": "equation_box",
                                "title": "Conditional Flow Matching Loss",
                                "latex": r"\mathcal{L}_{\text{FM}} = \mathbb{E}_{t, z_0, \epsilon}\left[\left\| v_{\theta}(z_t, t, c) - (\epsilon - z_0) \right\|_2^2\right]",
                                "tone": "lavender",
                            },
                            {
                                "id": "b2_2",
                                "kind": "flow_chain",
                                "steps": [
                                    {"label": "$z_t$", "sub": "Noisy", "shape": "box", "tone": "neutral"},
                                    {"label": "MM-DiT", "sub": "×24", "shape": "stack", "tone": "blue", "badge": "frozen"},
                                    {"label": "+", "sub": "", "shape": "op", "tone": "peach"},
                                    {"label": "Zero-Conv", "sub": "Adapter", "shape": "box", "tone": "peach", "badge": "trainable"},
                                ],
                            },
                        ],
                    },
                    {
                        "id": "p2_2",
                        "code": "2.2",
                        "title": "Noise Schedule Envelope",
                        "header_tone": "peach",
                        "blocks": [
                            {
                                "id": "b2_3",
                                "kind": "mini_chart",
                                "chart_type": "bell",
                                "title": "Logit-Normal Timestep Sampling",
                                "xlabel": "Timestep $t$",
                                "ylabel": "Density",
                                "conceptual": True,
                                "tone": "peach",
                            },
                        ],
                    },
                ],
            },
            {
                "id": "r3",
                "badge": "Stage 3",
                "title": "ODE Sampling, Latent VAE Decoding & Quantitative Evaluation",
                "weight": 1.35,
                "panels": [
                    {
                        "id": "p3_1",
                        "code": "3.1",
                        "title": "Inference Trajectory",
                        "header_tone": "blue",
                        "row": 0,
                        "blocks": [
                            {
                                "id": "b3_1",
                                "kind": "flow_chain",
                                "steps": [
                                    {"label": "$z_1 \\sim \\mathcal{N}(0,I)$", "sub": "Prior", "shape": "box", "tone": "neutral"},
                                    {"label": "Euler ODE", "sub": "20 Steps", "shape": "pill", "tone": "lavender"},
                                    {"label": "VAE Decoder", "sub": "8× Upsample", "shape": "trapezoid_inv", "tone": "mint", "badge": "frozen"},
                                    {"label": "Image $\\hat{x}$", "sub": "$H\\times W\\times 3$", "shape": "box", "tone": "peach"},
                                ],
                            },
                            {
                                "id": "b3_2",
                                "kind": "bullet_list",
                                "numbered": True,
                                "items": [
                                    "**Classifier-Free Guidance:** Scale $w=5.0$ balances fidelity and prompt adherence.",
                                    "**Zero-Initialized Residual:** Preserves pretrained DiT generation prior at step 0.",
                                ],
                            },
                        ],
                    },
                    {
                        "id": "p3_2",
                        "code": "3.2",
                        "title": "Benchmark Comparison",
                        "header_tone": "mint",
                        "row": 0,
                        "blocks": [
                            {
                                "id": "b3_3",
                                "kind": "table_mini",
                                "headers": ["Method", "FID ↓", "CLIP ↑", "Steps"],
                                "rows": [
                                    ["ControlNet", "14.2", "0.312", "50"],
                                    ["T2I-Adapter", "15.8", "0.308", "50"],
                                    ["Ours (DiT)", "9.4", "0.336", "20"],
                                ],
                                "highlight_last": True,
                                "tone": "mint",
                            },
                            {
                                "id": "b3_4",
                                "kind": "metric_cards",
                                "items": [
                                    {"label": "FID Score", "value": "9.4", "sub": "-4.8 vs CN", "tone": "mint"},
                                    {"label": "NFE Steps", "value": "20", "sub": "2.5× Faster", "tone": "peach"},
                                ],
                            },
                        ],
                    },
                ],
            },
        ],
        "connectors": [
            {"from": "r1", "to": "r2", "label": "$\\mathbf{c}_{\\text{txt}}, \\mathbf{c}_{\\text{str}}$", "style": "main"},
            {"from": "r2", "to": "r3", "label": "$v_{\\theta}$", "style": "main"},
        ],
    },
}
