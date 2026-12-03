"""First-class Word (.docx), LaTeX (.tex), PDF, Markdown, and arXiv I/O.

Highlights:
- Imports .docx (paragraphs, headings, tables), .tex (preserving preamble & LaTeX commands),
  .pdf (PyMuPDF), .md, and arXiv IDs (lossless LaTeXML HTML math).
- Exports native Microsoft Word (.docx) WITH GENUINE TRACK CHANGES (<w:ins>/<w:del> XML)
  so advisors & co-authors can accept/reject edits inside Microsoft Word!
- Exports clean publication .docx, clean .tex, and MathJax-rendered HTML.
"""
from __future__ import annotations

import copy
import difflib
import hashlib
import html as _html
import io
import json
import mimetypes
import os
import re
import shutil
import subprocess
import tempfile
import threading
from collections import OrderedDict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pymupdf
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor
from lxml import etree

from backend.config import DATA_DIR

DOC_ASSETS_DIR = DATA_DIR / "doc_assets"
DOC_ASSETS_DIR.mkdir(parents=True, exist_ok=True)
_PDF_PAGE_CACHE: OrderedDict[tuple[str, int, int, int], bytes] = OrderedDict()
_WORD_COM_LOCK = threading.Lock()

ARXIV_RE = re.compile(r"^(?:arxiv:)?(\d{4}\.\d{4,5}(?:v\d+)?)$", re.I)

# ---------- Sample English Paper (Pre-loaded for instant out-of-the-box experience) ----------
SAMPLE_PAPER = {
    "id": "sample-cvpr-2026",
    "title": "HierAttn-Net: Adaptive Cross-Scale Token Routing for High-Resolution Vision-Language Understanding",
    "source_type": "latex",
    "venue": "CVPR / ICCV",
    "content": r"""\section{Abstract}
In recent years, deep learning has developed rapidly and multimodal large language models have achieved remarkable progress in vision-language understanding. However, existing methods always suffer from quadratic computational complexity when processing high-resolution images, which makes them inefficient in practical deployment. To this end, we adopt a novel hierarchical token routing framework named HierAttn-Net, which delves into the intricate interplay between local fine-grained patches and global semantic priors. Specifically, we design a dynamic gating mechanism to selectively preserve informative visual tokens while discarding redundant background regions. The experimental results show that our proposed method completely solves the resolution bottleneck and proves the superiority of our design on DocVQA, ChartQA, and TextVQA benchmarks, significantly outperforming previous baselines by up to 4.8% while reducing FLOPs by 41.2%.

\section{Introduction}
With the rapid development of Vision-Language Models (VLMs), high-resolution perception has become a pivotal capability for document understanding, chart reasoning, and fine-grained visual question answering \cite{liu2024llavanext,chen2024internvl}. Besides, conventional patch-splitting pipelines treat every spatial region equally, producing thousands of redundant background tokens that overwhelm the language backbone.

In this way, naively scaling input resolution leads to prohibitive memory footprint and latency. Meanwhile, existing token pruning approaches rely on static top-k selection or heuristic attention thresholds, which don't adapt well to dense text regions where small characters carry critical semantics \cite{bolya2023tome,chen2024fastv}. Consequently, there is a pressing need for a content-aware routing mechanism that dynamically allocates token capacity according to local information density.

In order to verify the effectiveness of adaptive routing, we formulate token selection as a differentiable budget-constrained optimization problem. Our method seamlessly integrates a lightweight Cross-Scale Importance Estimator (CSIE) with a Residual Semantic Merger (RSM) so that discarded background tokens still contribute global context without inflating sequence length.

\section{Method}
Given an input image $I \in \mathbb{R}^{H \times W \times 3}$, a visual encoder extracts multi-scale patch embeddings $\mathbf{X} \in \mathbb{R}^{N \times D}$, where $N$ denotes the total number of visual patches and $D$ is the hidden dimension. Rather than uniformly downsampling all spatial locations, we estimate the semantic saliency score of each patch conditioned on the text query embedding $\mathbf{q} \in \mathbb{R}^{D}$:
\begin{equation}
s_i = \sigma\left( \frac{(\mathbf{W}_q \mathbf{q})^\top (\mathbf{W}_k \mathbf{x}_i)}{\sqrt{D}} + \alpha \cdot \mathrm{MLP}(\mathbf{x}_i) \right), \quad i = 1, \dots, N
\label{eq:saliency}
\end{equation}
where $\sigma(\cdot)$ is the sigmoid activation, $\mathbf{W}_q, \mathbf{W}_k \in \mathbb{R}^{D \times D}$ are learnable projection matrices, and $\alpha$ balances query-guided relevance against intrinsic visual salience.

Based on the saliency distribution, we partition visual tokens into a retained high-resolution set $\mathcal{R}$ and a pruned background set $\mathcal{P}$. To prevent loss of global scene layout, the pruned tokens are aggregated into $M$ compact summary tokens via saliency-weighted pooling:
\begin{equation}
\mathbf{z}_m = \sum_{j \in \mathcal{P}_m} \frac{\exp(s_j / \tau)}{\sum_{u \in \mathcal{P}_m} \exp(s_u / \tau)} \mathbf{x}_j
\label{eq:merge}
\end{equation}
where $\tau$ is a learnable temperature parameter controlling aggregation sharpness. Finally, the LLM backbone receives the concatenated token sequence $[\mathbf{X}_{\mathcal{R}}; \mathbf{Z}]$, reducing visual token length from $N$ to $|\mathcal{R}| + M$.

\section{Experiments}
We evaluate HierAttn-Net on five high-resolution benchmarks: DocVQA, ChartQA, InfoVQA, TextVQA, and OCRBench. All experiments are conducted on 8 NVIDIA A100 GPUs using identical training recipes for fair comparison. As shown in Table 1, our approach achieves 91.4% ANLS on DocVQA and 83.6% relaxed accuracy on ChartQA while cutting visual token FLOPs by 41.2%. Moreover, ablation studies confirm that combining query-guided gating with residual merging yields consistent gains across both 7B and 13B language backbones.
""",
    "bibtex": r"""@inproceedings{liu2024llavanext,
  title={Improved Baselines with Visual Instruction Tuning},
  author={Liu, Haotian and Li, Chunyuan and Li, Yuheng and Lee, Yong Jae},
  booktitle={Proceedings of the IEEE/CVF Conference on Computer Vision and Pattern Recognition (CVPR)},
  year={2024}
}

@inproceedings{chen2024internvl,
  title={InternVL: Scaling up Vision Foundation Models and Aligning for Generic Visual-Linguistic Tasks},
  author={Chen, Zhe and Wu, Jiannan and Wang, Wenhai and Su, Weijie and Chen, Guo and Xing, Sen and Zhong, Muyan and Zhang, Qinglong and Zhu, Xizhou and Lu, Lewei and others},
  booktitle={Proceedings of the IEEE/CVF Conference on Computer Vision and Pattern Recognition (CVPR)},
  year={2024}
}

@inproceedings{bolya2023tome,
  title={Token Merging: Your ViT But Faster},
  author={Bolya, Daniel and Fu, Cheng-Yang and Dai, Xiaoliang and Zhang, Peizhao and Feichtenhofer, Christoph and Hoffman, Judy},
  booktitle={International Conference on Learning Representations (ICLR)},
  year={2023}
}

@inproceedings{chen2024fastv,
  title={An Image is Worth 1/2 Tokens After Layer 2: Plug-and-Play Inference Acceleration for Large Vision-Language Models},
  author={Chen, Liang and Zhao, Haozhe and Liu, Tianyu and Bai, Shuai and Lin, Junyang and Zhou, Chang and Chang, Baobao},
  booktitle={European Conference on Computer Vision (ECCV)},
  year={2024}
}
""",
}


def parse_outline(content: str, source_type: str = "latex") -> list[dict[str, Any]]:
    """Extract clean structural outline (sections, equations, figures, tables) for the left drawer."""
    outline: list[dict[str, Any]] = []
    lines = content.splitlines()
    for lineno, line in enumerate(lines, 1):
        s = line.strip()
        # LaTeX headings
        m_tex = re.match(r"^\\(section|subsection|subsubsection)\*?\{((?:[^{}]|\{[^{}]*\})*)\}", s)
        if m_tex:
            lvl = {"section": 1, "subsection": 2, "subsubsection": 3}[m_tex.group(1)]
            outline.append({"kind": "section", "level": lvl, "title": m_tex.group(2).strip(), "line": lineno})
            continue
        # Markdown headings
        m_md = re.match(r"^(#{1,3})\s+(.+)$", s)
        if m_md:
            outline.append({"kind": "section", "level": len(m_md.group(1)), "title": m_md.group(2).strip(), "line": lineno})
            continue
        # Equation labels
        m_eq = re.search(r"\\label\{(eq:[^}]+)\}", s)
        if m_eq:
            outline.append({"kind": "equation", "level": 2, "title": m_eq.group(1), "line": lineno})
    return outline


_M_NS = "http://schemas.openxmlformats.org/officeDocument/2006/math"
_W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
_A_NS = "http://schemas.openxmlformats.org/drawingml/2006/main"
_R_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
_V_NS = "urn:schemas-microsoft-com:vml"

_OMML_UNICODE_MAP = {
    "∑": r"\sum",
    "∫": r"\int",
    "∬": r"\iint",
    "∏": r"\prod",
    "⋃": r"\bigcup",
    "⋂": r"\bigcap",
    "±": r"\pm",
    "∓": r"\mp",
    "×": r"\times",
    "÷": r"\div",
    "·": r"\cdot",
    "≤": r"\le",
    "≥": r"\ge",
    "≠": r"\ne",
    "≈": r"\approx",
    "∞": r"\infty",
    "∈": r"\in",
    "∉": r"\notin",
    "⊂": r"\subset",
    "⊆": r"\subseteq",
    "∪": r"\cup",
    "∩": r"\cap",
    "→": r"\to",
    "←": r"\leftarrow",
    "⇒": r"\Rightarrow",
    "⇔": r"\Leftrightarrow",
    "∂": r"\partial",
    "∇": r"\nabla",
    "α": r"\alpha",
    "β": r"\beta",
    "γ": r"\gamma",
    "δ": r"\delta",
    "ε": r"\varepsilon",
    "ϵ": r"\epsilon",
    "ζ": r"\zeta",
    "η": r"\eta",
    "θ": r"\theta",
    "λ": r"\lambda",
    "μ": r"\mu",
    "ν": r"\nu",
    "ξ": r"\xi",
    "π": r"\pi",
    "ρ": r"\rho",
    "σ": r"\sigma",
    "τ": r"\tau",
    "φ": r"\phi",
    "ϕ": r"\varphi",
    "χ": r"\chi",
    "ψ": r"\psi",
    "ω": r"\omega",
    "Γ": r"\Gamma",
    "Δ": r"\Delta",
    "Θ": r"\Theta",
    "Λ": r"\Lambda",
    "Ξ": r"\Xi",
    "Π": r"\Pi",
    "Σ": r"\Sigma",
    "Φ": r"\Phi",
    "Ψ": r"\Psi",
    "Ω": r"\Omega",
    "°": r"^\circ",
}


def _local_tag(el) -> str:
    tag = str(getattr(el, "tag", ""))
    return tag.split("}", 1)[-1] if "}" in tag else tag


def _omml_to_latex(el) -> str:
    """Convert Word Office Math (OMML <m:oMath>) XML nodes into clean KaTeX-ready LaTeX."""
    tag = _local_tag(el)
    if tag == "t":
        txt = el.text or ""
        out = []
        for ch in txt:
            out.append((_OMML_UNICODE_MAP[ch] + " ") if ch in _OMML_UNICODE_MAP else ch)
        return "".join(out)
    if tag in ("oMath", "oMathPara", "e", "num", "den", "sub", "sup", "deg", "lim", "fName"):
        return "".join(_omml_to_latex(c) for c in el)
    if tag == "r":
        return "".join(_omml_to_latex(c) for c in el if _local_tag(c) == "t")
    if tag == "f":
        num = "".join(_omml_to_latex(c) for c in el if _local_tag(c) == "num").strip()
        den = "".join(_omml_to_latex(c) for c in el if _local_tag(c) == "den").strip()
        return f"\\frac{{{num}}}{{{den}}}"
    if tag == "sSup":
        base = "".join(_omml_to_latex(c) for c in el if _local_tag(c) == "e").strip() or "{}"
        sup = "".join(_omml_to_latex(c) for c in el if _local_tag(c) == "sup").strip()
        return f"{{{base}}}^{{{sup}}}"
    if tag == "sSub":
        base = "".join(_omml_to_latex(c) for c in el if _local_tag(c) == "e").strip() or "{}"
        sub = "".join(_omml_to_latex(c) for c in el if _local_tag(c) == "sub").strip()
        return f"{{{base}}}_{{{sub}}}"
    if tag == "sSubSup":
        base = "".join(_omml_to_latex(c) for c in el if _local_tag(c) == "e").strip() or "{}"
        sub = "".join(_omml_to_latex(c) for c in el if _local_tag(c) == "sub").strip()
        sup = "".join(_omml_to_latex(c) for c in el if _local_tag(c) == "sup").strip()
        return f"{{{base}}}_{{{sub}}}^{{{sup}}}"
    if tag == "rad":
        deg = "".join(_omml_to_latex(c) for c in el if _local_tag(c) == "deg").strip()
        body = "".join(_omml_to_latex(c) for c in el if _local_tag(c) == "e").strip()
        return f"\\sqrt[{deg}]{{{body}}}" if deg else f"\\sqrt{{{body}}}"
    if tag == "nary":
        chr_el = el.find(f".//{{{_M_NS}}}chr")
        sym = chr_el.get(f"{{{_M_NS}}}val") if chr_el is not None else "∑"
        op = _OMML_UNICODE_MAP.get(sym or "∑", r"\sum")
        sub = "".join(_omml_to_latex(c) for c in el if _local_tag(c) == "sub").strip()
        sup = "".join(_omml_to_latex(c) for c in el if _local_tag(c) == "sup").strip()
        body = "".join(_omml_to_latex(c) for c in el if _local_tag(c) == "e").strip()
        s = op
        if sub:
            s += f"_{{{sub}}}"
        if sup:
            s += f"^{{{sup}}}"
        return f"{s} {body}"
    if tag == "d":
        beg_el = el.find(f".//{{{_M_NS}}}begChr")
        end_el = el.find(f".//{{{_M_NS}}}endChr")
        beg = (beg_el.get(f"{{{_M_NS}}}val") if beg_el is not None else "(") or "("
        end = (end_el.get(f"{{{_M_NS}}}val") if end_el is not None else ")") or ")"
        beg_tex = r"\{" if beg == "{" else beg
        end_tex = r"\}" if end == "}" else end
        parts = ["".join(_omml_to_latex(x) for x in c).strip() for c in el if _local_tag(c) == "e"]
        return f"\\left{beg_tex} " + ", ".join(parts) + f" \\right{end_tex}"
    if tag == "acc":
        chr_el = el.find(f".//{{{_M_NS}}}chr")
        ch = (chr_el.get(f"{{{_M_NS}}}val") if chr_el is not None else "^") or "^"
        body = "".join(_omml_to_latex(c) for c in el if _local_tag(c) == "e").strip()
        acc_map = {"^": r"\hat", "\u0302": r"\hat", "~": r"\tilde", "\u0303": r"\tilde", "\u0304": r"\bar", "\u20d7": r"\vec", "\u0307": r"\dot"}
        cmd = acc_map.get(ch, r"\hat")
        return f"{cmd}{{{body}}}"
    if tag == "bar":
        body = "".join(_omml_to_latex(c) for c in el if _local_tag(c) == "e").strip()
        return f"\\overline{{{body}}}"
    if tag == "func":
        fname = "".join(_omml_to_latex(c) for c in el if _local_tag(c) == "fName").strip()
        body = "".join(_omml_to_latex(c) for c in el if _local_tag(c) == "e").strip()
        return f"\\operatorname{{{fname}}}({body})" if fname else body
    if tag == "m":
        rows = []
        for mr in el:
            if _local_tag(mr) == "mr":
                cells = ["".join(_omml_to_latex(c) for c in cell).strip() for cell in mr if _local_tag(cell) == "e"]
                rows.append(" & ".join(cells))
        return r"\begin{matrix} " + r" \\ ".join(rows) + r" \end{matrix}"
    if tag in ("limLow", "limUpp"):
        base = "".join(_omml_to_latex(c) for c in el if _local_tag(c) == "e").strip()
        lim = "".join(_omml_to_latex(c) for c in el if _local_tag(c) == "lim").strip()
        op = "_" if tag == "limLow" else "^"
        return f"{base}{op}{{{lim}}}"
    return "".join(_omml_to_latex(c) for c in el if _local_tag(c) not in ("rPr", "ctrlPr", "fPr", "dPr", "naryPr", "radPr", "sSubPr", "sSupPr", "sSubSupPr", "accPr", "barPr", "mPr"))


def _detect_docx_heading_or_title(p_el, style_name: str) -> tuple[str, int]:
    """Detect whether a Word paragraph is Title, Heading 1..4 (EN & ZH / WPS / outlineLvl), or normal body."""
    low = (style_name or "").strip().lower()
    if low in ("title", "标题") or (low.startswith("title") and not re.search(r"\d", low)):
        return "title", 0
    for lvl in (1, 2, 3, 4):
        if f"heading {lvl}" in low or f"heading{lvl}" in low or f"标题 {lvl}" in low or f"标题{lvl}" in low:
            return "heading", lvl
    # Fallback to explicit OOXML <w:pPr><w:outlineLvl w:val="0..3"/>
    pPr = p_el.find(f"{{{_W_NS}}}pPr")
    if pPr is not None:
        ol = pPr.find(f"{{{_W_NS}}}outlineLvl")
        if ol is not None:
            try:
                v = int(ol.get(f"{{{_W_NS}}}val", "9"))
                if 0 <= v <= 3:
                    return "heading", v + 1
            except Exception:
                pass
    return "paragraph", 0


def _wrap_inline_markdown(txt: str, is_b: bool, is_i: bool, va_val: str, is_heading: bool) -> str:
    """Wrap a coalesced run with inline markdown while keeping leading/trailing spaces outside markers."""
    if not txt:
        return ""
    if va_val == "superscript" and len(txt.strip()) <= 16 and txt.strip():
        m = re.match(r"^(\s*)([\s\S]*?)(\s*)$", txt)
        return f"{m.group(1)}$^{{{m.group(2)}}}${m.group(3)}" if m else f"$^{{{txt.strip()}}}$"
    if va_val == "subscript" and len(txt.strip()) <= 16 and txt.strip():
        m = re.match(r"^(\s*)([\s\S]*?)(\s*)$", txt)
        return f"{m.group(1)}$_{{{m.group(2)}}}${m.group(3)}" if m else f"$_{{{txt.strip()}}}$"
    if is_heading or not txt.strip():
        return txt
    m = re.match(r"^(\s*)([\s\S]*?)(\s*)$", txt)
    if not m or not m.group(2):
        return txt
    lead, core, trail = m.group(1), m.group(2), m.group(3)
    if is_b and is_i:
        return f"{lead}***{core}***{trail}"
    if is_b:
        return f"{lead}**{core}**{trail}"
    if is_i:
        return f"{lead}*{core}*{trail}"
    return txt


def _extract_docx_paragraph(
    p_el,
    rel_to_url: dict[str, str],
    is_heading: bool = False,
) -> tuple[str, list[str], bool, bool]:
    """Extract clean, coalesced text + embedded image URLs from a Word <w:p> without fragmenting runs."""
    segs: list[tuple[Any, ...]] = []
    inline_imgs: list[str] = []
    has_display_math = False
    has_omml = False

    def _collect_run(r_el) -> None:
        for blip in r_el.findall(f".//{{{_A_NS}}}blip"):
            rid = blip.get(f"{{{_R_NS}}}embed")
            if rid and rid in rel_to_url:
                inline_imgs.append(rel_to_url[rid])
        for vimg in r_el.findall(f".//{{{_V_NS}}}imagedata"):
            rid = vimg.get(f"{{{_R_NS}}}id")
            if rid and rid in rel_to_url:
                inline_imgs.append(rel_to_url[rid])
        # Extract text, tabs, and soft line breaks in exact child order
        r_pieces: list[str] = []
        for ch in r_el:
            ct = _local_tag(ch)
            if ct == "t":
                r_pieces.append(ch.text or "")
            elif ct == "tab":
                r_pieces.append("\t")
            elif ct == "br":
                br_type = ch.get(f"{{{_W_NS}}}type", "")
                if br_type not in ("page", "column"):
                    r_pieces.append("\n")
        run_txt = "".join(r_pieces)
        if not run_txt:
            return
        rPr = r_el.find(f"{{{_W_NS}}}rPr")
        b_el = rPr.find(f"{{{_W_NS}}}b") if rPr is not None else None
        i_el = rPr.find(f"{{{_W_NS}}}i") if rPr is not None else None
        is_b = b_el is not None and str(b_el.get(f"{{{_W_NS}}}val", "1")).lower() not in ("0", "false")
        is_i = i_el is not None and str(i_el.get(f"{{{_W_NS}}}val", "1")).lower() not in ("0", "false")
        va = rPr.find(f"{{{_W_NS}}}vertAlign") if rPr is not None else None
        va_val = va.get(f"{{{_W_NS}}}val") if va is not None else ""
        if segs and segs[-1][0] == "run" and segs[-1][2:] == (is_b, is_i, va_val):
            segs[-1] = ("run", segs[-1][1] + run_txt, is_b, is_i, va_val)
        else:
            segs.append(("run", run_txt, is_b, is_i, va_val))

    def _walk(container) -> None:
        nonlocal has_display_math, has_omml
        for node in container:
            ntag = _local_tag(node)
            if ntag == "oMathPara":
                tex = re.sub(r"\s*\n+\s*", " ", _omml_to_latex(node).strip()).strip()
                if tex:
                    has_display_math = True
                    has_omml = True
                    segs.append(("math_disp", tex))
            elif ntag == "oMath":
                tex = re.sub(r"\s*\n+\s*", " ", _omml_to_latex(node).strip()).strip()
                if tex:
                    has_omml = True
                    segs.append(("math_inline", tex))
            elif ntag == "r":
                _collect_run(node)
            elif ntag in ("hyperlink", "ins", "smartTag", "sdt", "fldSimple"):
                if ntag == "sdt":
                    sdt_c = node.find(f"{{{_W_NS}}}sdtContent")
                    if sdt_c is not None:
                        _walk(sdt_c)
                else:
                    _walk(node)
            # Deliberately skip <w:del> (deleted tracked text)

    _walk(p_el)

    non_math_text = any(s[0] == "run" and s[1].strip() for s in segs)
    parts: list[str] = []
    for seg in segs:
        if seg[0] == "math_disp":
            tex = seg[1]
            if not non_math_text and len(segs) == 1:
                parts.append(f"$$\n{tex}\n$$")
            else:
                parts.append(f" $${tex}$$ ")
        elif seg[0] == "math_inline":
            parts.append(f"${seg[1]}$")
        else:
            parts.append(_wrap_inline_markdown(seg[1], seg[2], seg[3], seg[4], is_heading))

    txt = "".join(parts).strip()
    # Guarantee ONE Word paragraph NEVER contains internal blank lines (\n\n) so block splitting stays 1:1!
    txt = re.sub(r"\n[ \t]*\n+", "\n", txt)
    return txt, inline_imgs, has_display_math, has_omml


def import_docx_bytes(filename: str, data: bytes) -> dict[str, Any]:
    """Read a Word .docx cleanly, persisting the untouched original source.docx + structural source_map.json
    so exporting back to .docx preserves 100% of original fonts, margins, columns, headers, footers, styles,
    tables, images, and untouched OMML equations!
    """
    doc = Document(io.BytesIO(data))
    doc_id = f"docx-{hashlib.sha1(data).hexdigest()[:10]}"
    asset_dir = DOC_ASSETS_DIR / doc_id
    asset_dir.mkdir(parents=True, exist_ok=True)
    # Persist the exact untouched original .docx binary for lossless format-preserving round-trip export
    src_docx_path = asset_dir / "source.docx"
    if not src_docx_path.exists():
        src_docx_path.write_bytes(data)

    media_dir = asset_dir / "media"

    # Extract embedded media files keyed by relationship id (rId -> URL)
    rel_to_url: dict[str, str] = {}
    img_idx = 0
    for rid, rel in doc.part.rels.items():
        if "image" in str(rel.reltype).lower():
            try:
                blob = rel.target_part.blob
                ext = Path(str(rel.target_ref)).suffix.lower() or ".png"
                if ext in (".emf", ".wmf"):
                    continue
                img_idx += 1
                fname = f"fig_{img_idx}{ext}"
                media_dir.mkdir(parents=True, exist_ok=True)
                (media_dir / fname).write_bytes(blob)
                rel_to_url[rid] = f"/api/doc-assets/{doc_id}/media/{fname}"
            except Exception:
                continue

    blocks: list[str] = []
    blocks_meta: list[dict[str, Any]] = []
    title = Path(filename).stem
    title_body_idx: int | None = None
    para_map = {p._p: p for p in doc.paragraphs}
    table_map = {t._tbl: t for t in doc.tables}

    for body_idx, child in enumerate(doc.element.body):
        ctag = _local_tag(child)
        if ctag == "p":
            p = para_map.get(child)
            style_name = p.style.name if (p and p.style) else ""
            role, lvl = _detect_docx_heading_or_title(child, style_name)
            txt, inline_imgs, has_display_math, has_omml = _extract_docx_paragraph(
                child, rel_to_url, is_heading=(role in ("title", "heading"))
            )
            for u in inline_imgs:
                img_md = f"![Figure]({u})"
                blocks.append(img_md)
                blocks_meta.append({
                    "kind": "image",
                    "body_idx": body_idx,
                    "text": img_md,
                    "media_url": u,
                    "shared_with_text": bool(txt),
                })
            if not txt:
                continue
            if role == "title" and title_body_idx is None and not has_display_math:
                title = re.sub(r"\*+", "", txt).strip()
                title_body_idx = body_idx
                continue
            if role == "heading":
                clean_h = re.sub(r"\*+", "", txt).strip()
                prefix = "#" * min(4, lvl + 1) + " "
                h_block = f"{prefix}{clean_h}"
                blocks.append(h_block)
                blocks_meta.append({
                    "kind": "heading",
                    "level": lvl,
                    "prefix": prefix,
                    "body_idx": body_idx,
                    "text": h_block,
                    "raw_text": clean_h,
                    "has_images": bool(inline_imgs),
                    "has_omml": has_omml,
                })
            else:
                blocks.append(txt)
                blocks_meta.append({
                    "kind": "paragraph",
                    "body_idx": body_idx,
                    "text": txt,
                    "has_images": bool(inline_imgs),
                    "has_omml": has_omml,
                })
        elif ctag == "tbl":
            tbl = table_map.get(child)
            if not tbl:
                continue
            rows = [[re.sub(r"\s*\n+\s*", " ", cell.text.strip()).replace("|", "\\|") for cell in row.cells] for row in tbl.rows]
            if rows and rows[0]:
                ncols = len(rows[0])
                header = "| " + " | ".join(rows[0]) + " |"
                sep = "| " + " | ".join(["---"] * ncols) + " |"
                body_rows = []
                for r in rows[1:]:
                    padded = (r + [""] * ncols)[:ncols]
                    body_rows.append("| " + " | ".join(padded) + " |")
                tbl_md = "\n".join([header, sep] + body_rows)
                blocks.append(tbl_md)
                blocks_meta.append({
                    "kind": "table",
                    "body_idx": body_idx,
                    "text": tbl_md,
                    "rows": rows,
                })

    content = "\n\n".join(blocks)
    source_map = {
        "version": 2,
        "filename": filename,
        "orig_title": title,
        "title_body_idx": title_body_idx,
        "orig_content": content,
        "blocks": blocks_meta,
    }
    (asset_dir / "source_map.json").write_text(json.dumps(source_map, ensure_ascii=False, indent=2), encoding="utf-8")

    return {
        "title": title,
        "source_type": "docx",
        "filename": filename,
        "doc_id": doc_id,
        "image_count": len(rel_to_url),
        "content": content,
        "outline": parse_outline(content, "docx"),
    }


def _find_uncommented_tex_matches(text: str, pattern: str) -> list[re.Match]:
    """Find regex matches in LaTeX source while ignoring matches that appear after an unescaped `%` comment."""
    matches: list[re.Match] = []
    for m in re.finditer(pattern, text):
        line_start = text.rfind("\n", 0, m.start()) + 1
        prefix = text[line_start : m.start()]
        if re.search(r"(?<!\\)%", prefix):
            continue
        matches.append(m)
    return matches


def split_tex_document_lossless(text: str) -> tuple[str, str, str]:
    """Losslessly split LaTeX source into `(preamble, body, postamble)` with invariant `preamble + body + postamble == text`."""
    begins = _find_uncommented_tex_matches(text, r"\\begin\{document\}[ \t]*(?:\r?\n)?")
    if not begins:
        return "", text, ""
    m_b = begins[0]
    after = text[m_b.end() :]
    ends = _find_uncommented_tex_matches(after, r"[ \t]*\\end\{document\}")
    if ends:
        end_start = m_b.end() + ends[-1].start()
        return text[: m_b.end()], text[m_b.end() : end_start], text[end_start:]
    return text[: m_b.end()], after, ""


def import_tex_bytes(filename: str, data: bytes) -> dict[str, Any]:
    had_bom = data.startswith(b"\xef\xbb\xbf")
    text = data.decode("utf-8-sig", errors="replace")
    newline = "\r\n" if "\r\n" in text else "\n"
    doc_id = f"tex-{hashlib.sha1(data).hexdigest()[:10]}"
    asset_dir = DOC_ASSETS_DIR / doc_id
    asset_dir.mkdir(parents=True, exist_ok=True)
    if not (asset_dir / "source.tex").exists():
        (asset_dir / "source.tex").write_bytes(data)
    (asset_dir / "source_meta.json").write_text(
        json.dumps({"filename": filename, "newline": newline, "had_bom": had_bom}, ensure_ascii=False),
        encoding="utf-8",
    )

    tm = re.search(r"\\title(?:\[[^\]]*\])?\{((?:[^{}]|\{[^{}]*\})*)\}", text)
    title = re.sub(r"\\\\|\s+", " ", tm.group(1)).strip() if tm else Path(filename).stem
    am = re.search(r"\\author(?:\[[^\]]*\])?\{([\s\S]*?)\}", text)
    author = ""
    if am:
        raw_a = re.sub(r"\\(?:and|thanks\{[\s\S]*?\}|footnote\{[\s\S]*?\})", " · ", am.group(1))
        raw_a = re.sub(r"\\[a-zA-Z]+\*?\{([^}]*)\}", r"\1", raw_a)
        author = re.sub(r"\\\\|\s+", " ", raw_a).strip(" ·")[:180]

    preamble, body, postamble = split_tex_document_lossless(text)
    return {
        "title": title,
        "author": author,
        "source_type": "latex",
        "filename": filename,
        "doc_id": doc_id,
        "preamble": preamble,
        "postamble": postamble,
        "content": body,
        "outline": parse_outline(body, "latex"),
    }


def _infer_pdf_font_family(font_name: str, sample_text: str = "") -> str:
    low = (font_name or "").lower()
    if any(k in low for k in ("courier", "consolas", "mono", "cmtt", "inconsolata", "menlo", "fira")):
        return "mono"
    if any(k in low for k in ("simsun", "nsimsun", "song", "simhei", "yahei", "msyh", "kaiti", "fangsong", "noto", "pingfang", "sourcehan", "cjk", "stsong")):
        return "cjk"
    if any(k in low for k in ("arial", "helvetica", "calibri", "sans", "cmss", "inter", "roboto", "segoe", "verdana", "tahoma", "nimbus")):
        return "sans"
    if re.search(r"[\u4e00-\u9fff]", sample_text or ""):
        return "cjk"
    return "serif"


def _int_color_to_hex(color_int: int) -> str:
    c = int(color_int or 0) & 0xFFFFFF
    return f"#{c:06X}"


def _hex_to_rgb_unit(hex_color: str) -> tuple[float, float, float] | None:
    s = (hex_color or "").strip().lower()
    if s in ("transparent", "none", ""):
        return None
    hx = s.lstrip("#")
    if len(hx) != 6:
        return (1.0, 1.0, 1.0)
    try:
        return (int(hx[0:2], 16) / 255.0, int(hx[2:4], 16) / 255.0, int(hx[4:6], 16) / 255.0)
    except Exception:
        return (1.0, 1.0, 1.0)


def _sample_pdf_block_bg(pix: Any, page_w: float, page_h: float, bbox: list[float]) -> str:
    """Sample background color right around a block's corners from a low-res page pixmap."""
    try:
        sx = pix.width / max(1.0, page_w)
        sy = pix.height / max(1.0, page_h)
        x0, y0, x1, y1 = bbox
        pts = [
            (max(0, min(pix.width - 1, int((x0 - 1) * sx))), max(0, min(pix.height - 1, int((y0 - 1) * sy)))),
            (max(0, min(pix.width - 1, int((x1 + 1) * sx))), max(0, min(pix.height - 1, int((y0 - 1) * sy)))),
            (max(0, min(pix.width - 1, int((x0 - 1) * sx))), max(0, min(pix.height - 1, int((y1 + 1) * sy)))),
            (max(0, min(pix.width - 1, int((x1 + 1) * sx))), max(0, min(pix.height - 1, int((y1 + 1) * sy)))),
        ]
        samples = [pix.pixel(px, py)[:3] for px, py in pts]
        # Pick brightest sample (avoids hitting a glyph pixel or border rule)
        r, g, b = max(samples, key=lambda rgb: rgb[0] + rgb[1] + rgb[2])
        if r >= 246 and g >= 246 and b >= 246:
            return "#FFFFFF"
        return f"#{r:02X}{g:02X}{b:02X}"
    except Exception:
        return "#FFFFFF"


def _sort_pdf_page_blocks_reading_order(blocks: list[dict[str, Any]], page_w: float) -> list[dict[str, Any]]:
    """Column-aware reading order: keeps full-width headers/abstracts in place, reads left column top-to-bottom
    then right column top-to-bottom on two-column academic papers."""
    if len(blocks) <= 2:
        return sorted(blocks, key=lambda b: (round(b["bbox"][1] / 6), b["bbox"][0]))
    mid = page_w * 0.5
    left = [b for b in blocks if b["bbox"][2] <= mid + page_w * 0.04]
    right = [b for b in blocks if b["bbox"][0] >= mid - page_w * 0.04]
    full = [b for b in blocks if b not in left and b not in right]
    if len(left) >= 1 and len(right) >= 1 and (len(left) + len(right)) >= 3:
        full.sort(key=lambda b: (b["bbox"][1], b["bbox"][0]))
        left.sort(key=lambda b: (b["bbox"][1], b["bbox"][0]))
        right.sort(key=lambda b: (b["bbox"][1], b["bbox"][0]))
        # Split into vertical bands bounded by full-width elements (e.g. Title/Abstract/Full-width figure)
        ordered: list[dict[str, Any]] = []
        used_l: set[int] = set()
        used_r: set[int] = set()
        prev_y = -1e9
        for fb in full:
            fy = fb["bbox"][1]
            band_l = [b for i, b in enumerate(left) if i not in used_l and prev_y <= b["bbox"][1] < fy]
            band_r = [b for i, b in enumerate(right) if i not in used_r and prev_y <= b["bbox"][1] < fy]
            for b in band_l:
                used_l.add(left.index(b))
            for b in band_r:
                used_r.add(right.index(b))
            ordered.extend(band_l)
            ordered.extend(band_r)
            ordered.append(fb)
            prev_y = fb["bbox"][3]
        ordered.extend(b for i, b in enumerate(left) if i not in used_l)
        ordered.extend(b for i, b in enumerate(right) if i not in used_r)
        return ordered
    return sorted(blocks, key=lambda b: (round(b["bbox"][1] / 6), b["bbox"][0]))


def _extract_pdf_map(doc: Any, filename: str) -> dict[str, Any]:
    """Extract rich column-ordered PDF blocks + exact visual typography for lossless in-place PDF patching."""
    all_blocks: list[dict[str, Any]] = []
    sec_re = re.compile(r"^(?:Abstract|\d+\.?\s+[A-Z][A-Za-z0-9\s\-:]{2,60}|[IVX]+\.\s+[A-Z\s\-]{3,60})$")
    blk_seq = 0

    for p_idx, page in enumerate(doc):
        pw = float(page.rect.width)
        ph = float(page.rect.height)
        pix = page.get_pixmap(matrix=pymupdf.Matrix(0.5, 0.5), alpha=False)
        pdict = page.get_text("dict")
        page_blocks: list[dict[str, Any]] = []

        for b in pdict.get("blocks") or []:
            if b.get("type") != 0:
                continue
            lines = b.get("lines") or []
            if not lines:
                continue
            raw_lines: list[str] = []
            span_weights: list[tuple[int, str, float, bool, bool, int]] = []
            line_boxes: list[tuple[float, float, float, float]] = []

            for ln in lines:
                lb = ln.get("bbox")
                if lb and len(lb) == 4:
                    line_boxes.append((float(lb[0]), float(lb[1]), float(lb[2]), float(lb[3])))
                ln_parts: list[str] = []
                for sp in ln.get("spans") or []:
                    stxt = (sp.get("text") or "").replace("\xa0", " ").replace("\xad", "")
                    if not stxt:
                        continue
                    ln_parts.append(stxt)
                    w = len(stxt.strip())
                    if w > 0:
                        flags = int(sp.get("flags") or 0)
                        fname = str(sp.get("font") or "")
                        is_b = bool(flags & 16) or any(k in fname.lower() for k in ("bold", "bx", "black", "heavy", "demi"))
                        is_i = bool(flags & 2) or any(k in fname.lower() for k in ("italic", "oblique", "slanted", "ti"))
                        span_weights.append((w, fname, float(sp.get("size") or 10.0), is_b, is_i, int(sp.get("color") or 0)))
                ln_joined = "".join(ln_parts).strip()
                if ln_joined:
                    raw_lines.append(ln_joined)

            if not raw_lines:
                continue
            joined = "\n".join(raw_lines)
            clean_txt = re.sub(r"-\n(\w)", r"\1", joined).replace("\n", " ").strip()
            clean_txt = re.sub(r"\s+", " ", clean_txt)
            if not clean_txt:
                continue

            # Compute dominant visual typography weighted by character count
            if span_weights:
                font_totals: dict[tuple[str, float, bool, bool, int], int] = {}
                for w, fn, sz, is_b, is_i, col in span_weights:
                    key = (fn, round(sz * 2) / 2.0, is_b, is_i, col)
                    font_totals[key] = font_totals.get(key, 0) + w
                dom_fn, dom_sz, dom_b, dom_i, dom_col = max(font_totals.items(), key=lambda kv: kv[1])[0]
            else:
                dom_fn, dom_sz, dom_b, dom_i, dom_col = "Times", 10.0, False, False, 0

            bb = [round(float(v), 2) for v in b["bbox"]]
            # Measure line-height ratio from consecutive line tops
            lh = 1.22
            if len(line_boxes) >= 2:
                deltas = [line_boxes[i + 1][1] - line_boxes[i][1] for i in range(len(line_boxes) - 1) if line_boxes[i + 1][1] > line_boxes[i][1] + 2.0]
                if deltas:
                    avg_d = sum(deltas) / len(deltas)
                    lh = round(max(1.04, min(1.75, avg_d / max(5.0, dom_sz))), 2)

            # Detect first-line indent and text alignment
            blk_w = max(1.0, bb[2] - bb[0])
            indent = 0.0
            if len(line_boxes) >= 2:
                d_x0 = line_boxes[0][0] - bb[0]
                if 4.0 <= d_x0 <= blk_w * 0.28:
                    indent = round(d_x0, 1)

            align = "left"
            if len(line_boxes) >= 3:
                full_right = sum(1 for lb in line_boxes[:-1] if abs(lb[2] - bb[2]) <= 6.5)
                if full_right >= max(2, len(line_boxes) - 2):
                    align = "justify"
            if align == "left" and len(line_boxes) <= 3:
                blk_mid = (bb[0] + bb[2]) * 0.5
                if abs(blk_mid - pw * 0.5) <= 14.0 and blk_w < pw * 0.78:
                    align = "center"

            bg_hex = _sample_pdf_block_bg(pix, pw, ph, bb)
            page_blocks.append({
                "id": "",
                "page": p_idx + 1,
                "bbox": bb,
                "page_width": round(pw, 1),
                "page_height": round(ph, 1),
                "text": clean_txt,
                "font_name": dom_fn,
                "font_family": _infer_pdf_font_family(dom_fn, clean_txt),
                "font_size": round(dom_sz, 1),
                "bold": dom_b,
                "italic": dom_i,
                "color": _int_color_to_hex(dom_col),
                "line_height": lh,
                "align": align,
                "first_line_indent": indent,
                "bg_color": bg_hex,
            })

        ordered = _sort_pdf_page_blocks_reading_order(page_blocks, pw)
        for ob in ordered:
            ob["id"] = f"pb-{blk_seq}"
            blk_seq += 1
            all_blocks.append(ob)

    # Identify title & prose content blocks cleanly
    long_blocks = [b for b in all_blocks if len(b["text"]) >= 15]
    meta_title = (doc.metadata or {}).get("title") or ""
    title = meta_title.strip() if len(meta_title.strip()) >= 6 else (long_blocks[0]["text"][:140] if long_blocks else Path(filename).stem)

    content_blocks: list[dict[str, Any]] = []
    out_md: list[str] = []
    skip_first = long_blocks[0]["id"] if (long_blocks and len(meta_title.strip()) < 6) else None
    for b in long_blocks:
        if b["id"] == skip_first:
            continue
        t = b["text"]
        is_h = bool(sec_re.match(t) and len(t) < 80)
        md_t = f"## {t}" if is_h else t
        out_md.append(md_t)
        content_blocks.append({
            "block_id": b["id"],
            "page": b["page"],
            "bbox": b["bbox"],
            "is_heading": is_h,
            "text": md_t,
            "raw_text": t,
        })

    orig_content = "\n\n".join(out_md)
    return {
        "version": 1,
        "filename": filename,
        "orig_title": title,
        "orig_content": orig_content,
        "page_count": len(doc),
        "all_blocks": all_blocks,
        "content_blocks": content_blocks,
    }


def _load_or_build_pdf_map(doc_id: str) -> tuple[Path, dict[str, Any]]:
    safe_id = re.sub(r"[^A-Za-z0-9_-]", "", doc_id or "")
    asset_dir = DOC_ASSETS_DIR / safe_id
    src_pdf = asset_dir / "source.pdf"
    if not src_pdf.exists():
        raise FileNotFoundError(f"原始 PDF 文件不存在：{doc_id}")
    map_path = asset_dir / "pdf_map.json"
    if map_path.exists():
        try:
            data = json.loads(map_path.read_text(encoding="utf-8"))
            if isinstance(data, dict) and isinstance(data.get("all_blocks"), list):
                return src_pdf, data
        except Exception:
            pass
    doc = pymupdf.open(str(src_pdf))
    pdf_map = _extract_pdf_map(doc, src_pdf.name)
    doc.close()
    map_path.write_text(json.dumps(pdf_map, ensure_ascii=False, indent=2), encoding="utf-8")
    return src_pdf, pdf_map


def import_pdf_bytes(filename: str, data: bytes) -> dict[str, Any]:
    """Import a PDF paper: persist untouched original `source.pdf` + rich `pdf_map.json` for pixel-perfect
    Reader, direct PDF visual micro-editing, and lossless in-place PDF export."""
    doc_id = f"pdf-{hashlib.sha1(data).hexdigest()[:10]}"
    asset_dir = DOC_ASSETS_DIR / doc_id
    asset_dir.mkdir(parents=True, exist_ok=True)
    pdf_path = asset_dir / "source.pdf"
    if not pdf_path.exists():
        pdf_path.write_bytes(data)

    doc = pymupdf.open(stream=data, filetype="pdf")
    pdf_map = _extract_pdf_map(doc, filename)
    doc.close()
    (asset_dir / "pdf_map.json").write_text(json.dumps(pdf_map, ensure_ascii=False, indent=2), encoding="utf-8")

    content = pdf_map["orig_content"]
    return {
        "title": pdf_map["orig_title"],
        "source_type": "pdf",
        "filename": filename,
        "doc_id": doc_id,
        "pdf_doc_id": doc_id,
        "pdf_page_count": pdf_map["page_count"],
        "content": content,
        "outline": parse_outline(content, "markdown"),
    }


def get_pdf_page_blocks(
    pdf_path: Path,
    page_num: int,
    doc_id: str | None = None,
    revised_text: str | None = None,
    pdf_patches: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Return all clickable/micro-editable text blocks on `page_num` with exact PDF point boxes,
    typography, and any currently active polished text / visual micro-edit overrides."""
    if doc_id:
        _, pdf_map = _load_or_build_pdf_map(doc_id)
        pg_blocks = [dict(b) for b in (pdf_map.get("all_blocks") or []) if int(b.get("page", 0)) == int(page_num)]
        active_patches = _compute_pdf_patches(pdf_map, revised_text=revised_text, visual_patches=pdf_patches)
        patch_by_bid = {p["block_id"]: p for p in active_patches if p.get("block_id") and int(p.get("page", 0)) == int(page_num)}
        for blk in pg_blocks:
            blk["orig_text"] = blk["text"]
            blk["orig_bbox"] = list(blk["bbox"])
            pt = patch_by_bid.get(blk["id"])
            if pt:
                blk["modified"] = True
                blk["text"] = pt["text"]
                blk["bbox"] = list(pt["bbox"])
                for k in ("font_family", "font_size", "line_height", "bold", "italic", "color", "bg_color", "align", "first_line_indent"):
                    blk[k] = pt[k]
            else:
                blk["modified"] = False
        extra_boxes = [p for p in active_patches if not p.get("block_id") and int(p.get("page", 0)) == int(page_num)]
        doc = pymupdf.open(str(pdf_path))
        idx = max(0, min(len(doc) - 1, int(page_num) - 1))
        pw, ph = round(float(doc[idx].rect.width), 1), round(float(doc[idx].rect.height), 1)
        doc.close()
        return {
            "ok": True,
            "page": int(page_num),
            "page_width": pw,
            "page_height": ph,
            "blocks": pg_blocks,
            "extra_boxes": extra_boxes,
            "total_patch_count": len(active_patches),
        }
    doc = pymupdf.open(str(pdf_path))
    pdf_map = _extract_pdf_map(doc, pdf_path.name)
    idx = max(0, min(len(doc) - 1, int(page_num) - 1))
    pw, ph = round(float(doc[idx].rect.width), 1), round(float(doc[idx].rect.height), 1)
    doc.close()
    pg_blocks = [b for b in (pdf_map.get("all_blocks") or []) if int(b.get("page", 0)) == int(page_num)]
    return {"ok": True, "page": int(page_num), "page_width": pw, "page_height": ph, "blocks": pg_blocks, "extra_boxes": [], "total_patch_count": 0}


def _pdf_font_archive_and_css(
    font_family: str,
    font_size: float,
    line_height: float,
    bold: bool,
    italic: bool,
    color: str,
    align: str,
    first_line_indent: float = 0.0,
) -> tuple[Any, str]:
    """Build PyMuPDF Archive + CSS loading real Windows academic fonts (Times New Roman / Arial / SimSun / Courier)."""
    win_fonts = Path(r"C:\Windows\Fonts")
    arch = pymupdf.Archive(str(win_fonts)) if win_fonts.is_dir() else None
    face_rules: list[str] = []
    if arch is not None:
        font_specs = [
            ("PHSerif", "times.ttf", "normal", "normal"),
            ("PHSerif", "timesbd.ttf", "bold", "normal"),
            ("PHSerif", "timesi.ttf", "normal", "italic"),
            ("PHSerif", "timesbi.ttf", "bold", "italic"),
            ("PHSans", "arial.ttf", "normal", "normal"),
            ("PHSans", "arialbd.ttf", "bold", "normal"),
            ("PHSans", "ariali.ttf", "normal", "italic"),
            ("PHMono", "cour.ttf", "normal", "normal"),
            ("PHMono", "courbd.ttf", "bold", "normal"),
            ("PHCJK", "simsun.ttc", "normal", "normal"),
            ("PHCJK", "msyh.ttc", "bold", "normal"),
        ]
        for fam, fname, fw, fs in font_specs:
            if (win_fonts / fname).exists():
                face_rules.append(f"@font-face {{ font-family: '{fam}'; src: url('{fname}'); font-weight: {fw}; font-style: {fs}; }}")

    fam_stack = {
        "serif": "'PHSerif', 'PHCJK', serif",
        "sans": "'PHSans', 'PHCJK', sans-serif",
        "mono": "'PHMono', 'PHCJK', monospace",
        "cjk": "'PHCJK', 'PHSerif', serif",
    }.get(font_family or "serif", "'PHSerif', 'PHCJK', serif")

    safe_align = align if align in ("left", "center", "right", "justify") else "left"
    safe_col = color if re.fullmatch(r"#[0-9A-Fa-f]{6}", color or "") else "#000000"
    fw_css = "bold" if bold else "normal"
    fs_css = "italic" if italic else "normal"
    indent_css = f"text-indent: {max(0.0, float(first_line_indent)):.1f}pt;" if first_line_indent and first_line_indent > 0.5 else ""
    css = "\n".join(face_rules) + (
        f"\n* {{ margin: 0; padding: 0; font-family: {fam_stack}; font-size: {max(5.5, float(font_size)):.2f}pt; "
        f"line-height: {max(1.0, min(2.2, float(line_height))):.2f}; font-weight: {fw_css}; font-style: {fs_css}; "
        f"color: {safe_col}; text-align: {safe_align}; hyphens: none; {indent_css} }}"
    )
    return arch, css


_LATEX_PDF_HTML_MAP = {
    r"\alpha": "α", r"\beta": "β", r"\gamma": "γ", r"\delta": "δ", r"\epsilon": "ε", r"\varepsilon": "ε",
    r"\zeta": "ζ", r"\eta": "η", r"\theta": "θ", r"\lambda": "λ", r"\mu": "μ", r"\nu": "ν", r"\xi": "ξ",
    r"\pi": "π", r"\rho": "ρ", r"\sigma": "σ", r"\tau": "τ", r"\phi": "φ", r"\varphi": "φ", r"\chi": "χ",
    r"\psi": "ψ", r"\omega": "ω", r"\Gamma": "Γ", r"\Delta": "Δ", r"\Theta": "Θ", r"\Lambda": "Λ",
    r"\Sigma": "Σ", r"\Phi": "Φ", r"\Psi": "Ψ", r"\Omega": "Ω",
    r"\sum": "∑", r"\prod": "∏", r"\int": "∫", r"\infty": "∞", r"\partial": "∂", r"\nabla": "∇",
    r"\pm": "±", r"\times": "×", r"\cdot": "·", r"\le": "≤", r"\leq": "≤", r"\ge": "≥", r"\geq": "≥",
    r"\ne": "≠", r"\neq": "≠", r"\approx": "≈", r"\in": "∈", r"\notin": "∉", r"\subset": "⊂",
    r"\subseteq": "⊆", r"\cup": "∪", r"\cap": "∩", r"\to": "→", r"\rightarrow": "→", r"\Rightarrow": "⇒",
    r"\leftrightarrow": "↔", r"\top": "⊤", r"\dots": "…", r"\ldots": "…", r"\cdots": "⋯", r"\quad": "  ",
    r"\qquad": "    ", r"\,": " ", r"\;": " ", r"\left": "", r"\right": "", r"\|": "‖",
}


def _latex_math_to_clean_html(expr: str) -> str:
    """Convert LaTeX math into crisp readable HTML+Unicode typography for vector PDF patch boxes."""
    s = (expr or "").strip()
    s = re.sub(r"\\begin\{(?:aligned|align|equation|split|gather)\*?\}|\\end\{(?:aligned|align|equation|split|gather)\*?\}", "", s)
    s = re.sub(r"\\label\{[^}]*\}", "", s)
    s = s.replace("&=", "=").replace("&", " ").replace(r"\\", "\n")
    # Styled identifiers first so nested braces inside \frac{...}{...} unfold cleanly!
    s = re.sub(r"\\(?:mathbf|boldsymbol|bm)\{([^{}]+)\}", r"@@B@@\1@@/B@@", s)
    s = re.sub(r"\\(?:text|mathrm|operatorname|textrm)\{([^{}]+)\}", r"\1", s)
    s = re.sub(r"\\(?:mathcal|mathbb)\{([^{}]+)\}", r"@@I@@\1@@/I@@", s)
    # Convert \frac{a}{b} -> (a) / (b)
    for _ in range(3):
        s = re.sub(r"\\frac\{([^{}]+)\}\{([^{}]+)\}", r"(\1) / (\2)", s)
    s = re.sub(r"\\sqrt\{([^{}]+)\}", r"√(\1)", s)
    for k, v in _LATEX_PDF_HTML_MAP.items():
        s = re.sub(re.escape(k) + r"(?![A-Za-z])", v, s)
    s = re.sub(r"\\[a-zA-Z]+", "", s)
    s = _html.escape(s)
    # Subscripts & superscripts
    s = re.sub(r"\^\{([^{}]+)\}", r"<sup>\1</sup>", s)
    s = re.sub(r"_\{([^{}]+)\}", r"<sub>\1</sub>", s)
    s = re.sub(r"\^([A-Za-z0-9⊤])", r"<sup>\1</sup>", s)
    s = re.sub(r"_([A-Za-z0-9])", r"<sub>\1</sub>", s)
    s = s.replace("@@B@@", "<b>").replace("@@/B@@", "</b>").replace("@@I@@", "<i>").replace("@@/I@@", "</i>")
    s = re.sub(r"[ \t]{2,}", " ", s).strip()
    return s.replace("\n", "<br/>")


def _text_to_pdf_patch_html(text: str) -> str:
    clean = re.sub(r"^#{1,4}\s+", "", (text or "").strip())
    # Render embedded display & inline LaTeX math cleanly rather than printing raw backslashes
    tokens: list[str] = []

    def _stash(html_frag: str) -> str:
        idx = len(tokens)
        tokens.append(html_frag)
        return f"@@PHMATH{idx}@@"

    def _repl_disp(m: re.Match) -> str:
        inner = m.group(1) or m.group(2) or ""
        return _stash(f"<div style='text-align:center;margin:2pt 0;'><i>{_latex_math_to_clean_html(inner)}</i></div>")

    def _repl_in(m: re.Match) -> str:
        return _stash(f"<i>{_latex_math_to_clean_html(m.group(1))}</i>")

    work = re.sub(r"\$\$([\s\S]+?)\$\$|\\begin\{(?:equation|align)\*?\}([\s\S]+?)\\end\{(?:equation|align)\*?\}", _repl_disp, clean)
    work = re.sub(r"(?<!\$)\$([^$\n]+?)\$(?!\$)", _repl_in, work)

    esc = _html.escape(work)
    esc = re.sub(r"\*\*\*(?=\S)(.+?)(?<=\S)\*\*\*", r"<b><i>\1</i></b>", esc)
    esc = re.sub(r"\*\*(?=\S)(.+?)(?<=\S)\*\*", r"<b>\1</b>", esc)
    esc = re.sub(r"\*(?=\S)(.+?)(?<=\S)\*", r"<i>\1</i>", esc)
    esc = esc.replace("\n", "<br/>")
    for idx, frag in enumerate(tokens):
        esc = esc.replace(f"@@PHMATH{idx}@@", frag)
    return f"<p>{esc}</p>"


def _compute_pdf_patches(
    pdf_map: dict[str, Any],
    revised_text: str | None = None,
    visual_patches: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """Combine ONLY user-modified text blocks (from `revised_text` diff against `orig_content`)
    and explicit visual micro-edits (`visual_patches`). Untouched blocks produce ZERO patches."""
    all_by_id = {b["id"]: b for b in (pdf_map.get("all_blocks") or [])}
    content_blocks: list[dict[str, Any]] = list(pdf_map.get("content_blocks") or [])
    orig_content = str(pdf_map.get("orig_content") or "")

    patches_by_block: dict[str, dict[str, Any]] = {}
    extra_patches: list[dict[str, Any]] = []

    # 1. Text-level edits (from sentence-by-sentence polish cards or editor)
    if revised_text is not None:
        rev_norm = revised_text.replace("\r\n", "\n").strip()
        orig_norm = orig_content.replace("\r\n", "\n").strip()
        if rev_norm != orig_norm and content_blocks:
            orig_txts = [str(cb.get("text") or "") for cb in content_blocks]
            rev_blocks = [b.strip() for b in re.split(r"\n[ \t]*\n+", rev_norm) if b.strip()] if rev_norm else []
            sm = difflib.SequenceMatcher(None, orig_txts, rev_blocks, autojunk=False)

            def _add_auto_patch(cb: dict[str, Any], new_md_txt: str) -> None:
                bid = cb["block_id"]
                meta = all_by_id.get(bid)
                if not meta:
                    return
                new_clean = re.sub(r"^#{1,4}\s+", "", (new_md_txt or "").strip())
                if new_clean == str(meta.get("text") or "").strip():
                    return
                patches_by_block[bid] = {
                    "id": f"auto-{bid}",
                    "block_id": bid,
                    "page": meta["page"],
                    "orig_bbox": list(meta["bbox"]),
                    "bbox": list(meta["bbox"]),
                    "text": new_clean,
                    "font_family": meta.get("font_family", "serif"),
                    "font_size": float(meta.get("font_size", 10.0)),
                    "line_height": float(meta.get("line_height", 1.22)),
                    "bold": bool(meta.get("bold", False)),
                    "italic": bool(meta.get("italic", False)),
                    "color": str(meta.get("color", "#000000")),
                    "bg_color": str(meta.get("bg_color", "#FFFFFF")),
                    "align": str(meta.get("align", "left")),
                    "first_line_indent": float(meta.get("first_line_indent", 0.0)),
                }

            for tag, i1, i2, j1, j2 in sm.get_opcodes():
                if tag == "equal":
                    continue
                if tag == "delete":
                    for oi in range(i1, i2):
                        _add_auto_patch(content_blocks[oi], "")
                elif tag == "replace":
                    # Monotone 1-to-1 alignment inside modified chunk
                    m_len = i2 - i1
                    n_len = j2 - j1
                    paired = min(m_len, n_len)
                    for k in range(paired):
                        _add_auto_patch(content_blocks[i1 + k], rev_blocks[j1 + k])
                    for k in range(paired, m_len):
                        _add_auto_patch(content_blocks[i1 + k], "")

    # 2. Explicit visual micro-edits made directly on the PDF page override auto-patches
    for vp in (visual_patches or []):
        if not isinstance(vp, dict):
            continue
        bid = str(vp.get("block_id") or "").strip()
        pg = int(vp.get("page") or 1)
        bbox = vp.get("bbox")
        if not (isinstance(bbox, list) and len(bbox) == 4):
            continue
        orig_bbox = vp.get("orig_bbox")
        if orig_bbox is None and bid and bid in all_by_id:
            orig_bbox = list(all_by_id[bid]["bbox"])
        entry = {
            "id": str(vp.get("id") or f"vp-{len(extra_patches) + 1}"),
            "block_id": bid or None,
            "page": pg,
            "orig_bbox": [float(v) for v in orig_bbox] if (isinstance(orig_bbox, list) and len(orig_bbox) == 4) else None,
            "bbox": [float(v) for v in bbox],
            "text": str(vp.get("text") if vp.get("text") is not None else ""),
            "font_family": str(vp.get("font_family") or "serif"),
            "font_size": float(vp.get("font_size") or 10.0),
            "line_height": float(vp.get("line_height") or 1.22),
            "bold": bool(vp.get("bold", False)),
            "italic": bool(vp.get("italic", False)),
            "color": str(vp.get("color") or "#000000"),
            "bg_color": str(vp.get("bg_color") if vp.get("bg_color") is not None else "#FFFFFF"),
            "align": str(vp.get("align") or "left"),
            "first_line_indent": float(vp.get("first_line_indent") or 0.0),
        }
        if bid:
            patches_by_block[bid] = entry
        else:
            extra_patches.append(entry)

    return list(patches_by_block.values()) + extra_patches


def _apply_pdf_patches_to_page(page: Any, page_patches: list[dict[str, Any]]) -> None:
    """Apply true vector PDF redactions (text-only, never erasing figures/lines!) + crisp vector htmlbox text."""
    if not page_patches:
        return
    pw, ph = float(page.rect.width), float(page.rect.height)

    # Step 1: Redact ONLY old overlapping text inside orig_bbox (keep images & vector line-art 100% untouched!)
    has_redacts = False
    for pt in page_patches:
        ob = pt.get("orig_bbox")
        if ob and len(ob) == 4:
            r = pymupdf.Rect(
                max(0.0, ob[0] - 0.5),
                max(0.0, ob[1] - 0.5),
                min(pw, ob[2] + 0.5),
                min(ph, ob[3] + 0.8),
            )
            if r.width > 0.5 and r.height > 0.5:
                bg_rgb = _hex_to_rgb_unit(str(pt.get("bg_color", "#FFFFFF")))
                page.add_redact_annot(r, fill=bg_rgb if bg_rgb is not None else False)
                has_redacts = True
    if has_redacts:
        page.apply_redactions(
            images=pymupdf.PDF_REDACT_IMAGE_NONE,
            graphics=pymupdf.PDF_REDACT_LINE_ART_NONE,
        )

    # Step 2: Insert crisp vector text into each target bbox with automatic overflow safeguard
    for pt in page_patches:
        txt = str(pt.get("text") or "").strip()
        if not txt:
            continue
        tb = pt["bbox"]
        rect = pymupdf.Rect(
            max(0.0, tb[0]),
            max(0.0, tb[1]),
            min(pw, max(tb[0] + 12.0, tb[2] + 1.0)),
            min(ph, max(tb[1] + 10.0, tb[3] + 2.0)),
        )
        # If this is a brand-new box (no orig_bbox) with opaque background, draw clean fill behind it
        if not pt.get("orig_bbox"):
            bg_rgb = _hex_to_rgb_unit(str(pt.get("bg_color", "transparent")))
            if bg_rgb is not None:
                page.draw_rect(rect, color=None, fill=bg_rgb)

        req_fs = max(5.5, float(pt.get("font_size") or 10.0))
        is_explicit_visual = not str(pt.get("id") or "").startswith("auto-")
        arch, css = _pdf_font_archive_and_css(
            font_family=str(pt.get("font_family") or "serif"),
            font_size=req_fs,
            line_height=float(pt.get("line_height") or 1.22),
            bold=bool(pt.get("bold", False)),
            italic=bool(pt.get("italic", False)),
            color=str(pt.get("color") or "#000000"),
            align=str(pt.get("align") or "left"),
            first_line_indent=float(pt.get("first_line_indent") or 0.0),
        )
        html_str = _text_to_pdf_patch_html(txt)
        if is_explicit_visual:
            # Honor the user's explicit font_size without silently shrinking it back down!
            spare, _scale = page.insert_htmlbox(rect, html_str, css=css, archive=arch, scale_low=1.0)
            if spare < 0:
                extra_h = max(48.0, rect.height * 1.5, req_fs * 4.2)
                rect_exp = pymupdf.Rect(rect.x0, rect.y0, rect.x1, min(ph - 6.0, rect.y1 + extra_h))
                spare, _scale = page.insert_htmlbox(rect_exp, html_str, css=css, archive=arch, scale_low=1.0)
            if spare < 0:
                rect_max = pymupdf.Rect(rect.x0, rect.y0, min(pw - 6.0, max(rect.x1, rect.x0 + 80.0)), ph - 6.0)
                spare, _scale = page.insert_htmlbox(rect_max, html_str, css=css, archive=arch, scale_low=0.72)
            if spare < 0:
                rect_max = pymupdf.Rect(rect.x0, rect.y0, min(pw - 6.0, max(rect.x1, rect.x0 + 80.0)), ph - 6.0)
                page.insert_htmlbox(rect_max, html_str, css=css, archive=arch, scale_low=0.5)
        else:
            spare, _scale = page.insert_htmlbox(rect, html_str, css=css, archive=arch, scale_low=1.0)
            if spare < 0:
                spare, _scale = page.insert_htmlbox(rect, html_str, css=css, archive=arch, scale_low=0.78)
            if spare < 0:
                extra_h = min(req_fs * 2.0, 24.0)
                rect2 = pymupdf.Rect(rect.x0, rect.y0, rect.x1, min(ph - 4.0, rect.y1 + extra_h))
                page.insert_htmlbox(rect2, html_str, css=css, archive=arch, scale_low=0.55)


def export_pdf_bytes(
    doc_id: str,
    revised_text: str | None = None,
    pdf_patches: list[dict[str, Any]] | None = None,
) -> bytes:
    """Lossless PDF-in -> PDF-out exporter:
    - Zero user edits -> returns untouched original `source.pdf` 100% byte-for-byte identical.
    - User edits (polish cards + direct PDF visual micro-edits) -> patches ONLY modified regions in-place
      on `source.pdf`, keeping all untouched pages, two-column grids, figures, tables, formulas & bookmarks 100% intact.
    """
    src_pdf, pdf_map = _load_or_build_pdf_map(doc_id)
    patches = _compute_pdf_patches(pdf_map, revised_text=revised_text, visual_patches=pdf_patches)
    if not patches:
        return src_pdf.read_bytes()

    by_page: dict[int, list[dict[str, Any]]] = {}
    for pt in patches:
        by_page.setdefault(int(pt["page"]), []).append(pt)

    doc = pymupdf.open(str(src_pdf))
    for pnum, plist in by_page.items():
        if 1 <= pnum <= len(doc):
            _apply_pdf_patches_to_page(doc[pnum - 1], plist)
    out = doc.tobytes(garbage=3, deflate=True)
    doc.close()
    return out


def render_patched_pdf_page_png(
    doc_id: str,
    page_num: int,
    dpi: int = 175,
    revised_text: str | None = None,
    pdf_patches: list[dict[str, Any]] | None = None,
) -> bytes:
    """Render a single page of a patched PDF at `dpi` PNG for instant 1:1 live preview during PDF micro-editing."""
    src_pdf, pdf_map = _load_or_build_pdf_map(doc_id)
    patches = _compute_pdf_patches(pdf_map, revised_text=revised_text, visual_patches=pdf_patches)
    page_patches = [pt for pt in patches if int(pt["page"]) == int(page_num)]
    if not page_patches:
        return render_pdf_page_png(src_pdf, page_num=page_num, dpi=dpi)

    dpi = max(96, min(280, int(dpi)))
    doc = pymupdf.open(str(src_pdf))
    idx = max(0, min(len(doc) - 1, int(page_num) - 1))
    _apply_pdf_patches_to_page(doc[idx], page_patches)
    zoom = dpi / 72.0
    pix = doc[idx].get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), alpha=False)
    raw = pix.tobytes("png")
    doc.close()
    return raw


def resolve_doc_asset_path(doc_id: str, subpath: str) -> Path:
    safe_id = re.sub(r"[^A-Za-z0-9_-]", "", doc_id)
    base = (DOC_ASSETS_DIR / safe_id).resolve()
    target = (base / subpath.lstrip("/\\")).resolve()
    if base != target and base not in target.parents:
        raise ValueError("非法资源路径")
    if not target.exists() or not target.is_file():
        raise FileNotFoundError(f"资源不存在：{subpath}")
    return target


def read_doc_asset_bytes(doc_id: str, subpath: str) -> tuple[bytes, str]:
    p = resolve_doc_asset_path(doc_id, subpath)
    mime = mimetypes.guess_type(str(p))[0] or "application/octet-stream"
    return p.read_bytes(), mime


def get_pdf_reader_info(pdf_path: Path) -> dict[str, Any]:
    if not pdf_path.exists() or not pdf_path.is_file():
        raise FileNotFoundError(f"PDF 文件不存在：{pdf_path}")
    doc = pymupdf.open(str(pdf_path))
    pages = [{"page": i + 1, "width": round(pg.rect.width, 1), "height": round(pg.rect.height, 1)} for i, pg in enumerate(doc)]
    toc = [{"level": int(lv), "title": str(t).strip(), "page": int(pg)} for lv, t, pg in (doc.get_toc() or []) if pg >= 1]
    meta_title = (doc.metadata or {}).get("title") or pdf_path.stem
    doc.close()
    return {
        "ok": True,
        "title": meta_title,
        "page_count": len(pages),
        "pages": pages,
        "toc": toc[:60],
        "file_path": str(pdf_path),
    }


def render_pdf_page_png(pdf_path: Path, page_num: int, dpi: int = 170) -> bytes:
    if not pdf_path.exists():
        raise FileNotFoundError(f"PDF 文件不存在：{pdf_path}")
    dpi = max(96, min(280, int(dpi)))
    mtime = int(pdf_path.stat().st_mtime)
    key = (str(pdf_path), int(page_num), dpi, mtime)
    if key in _PDF_PAGE_CACHE:
        _PDF_PAGE_CACHE.move_to_end(key)
        return _PDF_PAGE_CACHE[key]
    doc = pymupdf.open(str(pdf_path))
    idx = max(0, min(len(doc) - 1, int(page_num) - 1))
    zoom = dpi / 72.0
    pix = doc[idx].get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), alpha=False)
    raw = pix.tobytes("png")
    doc.close()
    _PDF_PAGE_CACHE[key] = raw
    while len(_PDF_PAGE_CACHE) > 28:
        _PDF_PAGE_CACHE.popitem(last=False)
    return raw


def get_pdf_block_page_hints(doc_id: str) -> list[dict[str, Any]]:
    """Return lightweight `(text, page)` hints from `pdf_map.json` so whole-paper formula suggestions jump to exact PDF pages."""
    safe_id = re.sub(r"[^A-Za-z0-9_-]", "", doc_id or "")
    if not safe_id:
        return []
    map_path = DOC_ASSETS_DIR / safe_id / "pdf_map.json"
    if not map_path.exists():
        return []
    try:
        pmap = json.loads(map_path.read_text(encoding="utf-8"))
        out: list[dict[str, Any]] = []
        for b in pmap.get("all_blocks") or []:
            txt = str(b.get("text") or "").strip()
            pg = int(b.get("page") or 0)
            if txt and pg >= 1:
                out.append({"page": pg, "text": txt[:260]})
        return out
    except Exception:
        return []


# ---------- Whole-Document Faithful Word (.docx) Reader (Native Pagination + OOXML Fallback) ----------
def _convert_docx_to_pdf_native(docx_path: Path, out_pdf_path: Path) -> str | None:
    """Silently convert a `.docx` file to a paginated PDF using an isolated Word/WPS COM instance or LibreOffice.
    Uses `DispatchEx` so any existing user Word windows are NEVER affected or closed.
    """
    src_abs = str(docx_path.resolve())
    out_abs = str(out_pdf_path.resolve())
    out_pdf_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_pdf = out_pdf_path.with_suffix(".tmp.pdf")
    tmp_abs = str(tmp_pdf.resolve())

    if os.name == "nt":
        try:
            import pythoncom  # type: ignore
            import win32com.client  # type: ignore

            with _WORD_COM_LOCK:
                pythoncom.CoInitialize()
                try:
                    for prog_id, label in (
                        ("Word.Application", "word_com"),
                        ("KWPS.Application", "wps_com"),
                        ("WPS.Application", "wps_com"),
                    ):
                        app_obj = None
                        doc_obj = None
                        try:
                            app_obj = win32com.client.DispatchEx(prog_id)
                            try:
                                app_obj.Visible = False
                            except Exception:
                                pass
                            try:
                                app_obj.DisplayAlerts = 0
                            except Exception:
                                pass
                            if prog_id == "Word.Application":
                                doc_obj = app_obj.Documents.Open(
                                    FileName=src_abs,
                                    ConfirmConversions=False,
                                    ReadOnly=True,
                                    AddToRecentFiles=False,
                                    Visible=False,
                                )
                                # 17 = wdExportFormatPDF, CreateBookmarks=1 (wdExportCreateHeadingBookmarks)
                                doc_obj.ExportAsFixedFormat(
                                    OutputFileName=tmp_abs,
                                    ExportFormat=17,
                                    OpenAfterExport=False,
                                    OptimizeFor=0,
                                    CreateBookmarks=1,
                                )
                            else:
                                doc_obj = app_obj.Documents.Open(src_abs, False, True)
                                doc_obj.ExportAsFixedFormat(tmp_abs, 17)
                            if tmp_pdf.exists() and tmp_pdf.stat().st_size > 200:
                                tmp_pdf.replace(out_pdf_path)
                                return label
                        except Exception:
                            continue
                        finally:
                            if doc_obj is not None:
                                try:
                                    doc_obj.Close(SaveChanges=0)
                                except Exception:
                                    pass
                            if app_obj is not None:
                                try:
                                    app_obj.Quit(SaveChanges=0)
                                except Exception:
                                    pass
                finally:
                    try:
                        pythoncom.CoUninitialize()
                    except Exception:
                        pass
        except Exception:
            pass

    # Cross-platform / No-MS-Office fallback: LibreOffice headless
    soffice = shutil.which("soffice") or shutil.which("libreoffice")
    if not soffice and os.name == "nt":
        for cand in (
            r"C:\Program Files\LibreOffice\program\soffice.exe",
            r"C:\Program Files (x86)\LibreOffice\program\soffice.exe",
        ):
            if Path(cand).exists():
                soffice = cand
                break
    if soffice:
        try:
            res = subprocess.run(
                [soffice, "--headless", "--convert-to", "pdf", "--outdir", str(out_pdf_path.parent), src_abs],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                timeout=45,
                check=False,
            )
            generated = out_pdf_path.parent / (docx_path.stem + ".pdf")
            if res.returncode == 0 and generated.exists() and generated.stat().st_size > 200:
                if generated.resolve() != out_pdf_path.resolve():
                    generated.replace(out_pdf_path)
                return "libreoffice"
        except Exception:
            pass

    if tmp_pdf.exists():
        try:
            tmp_pdf.unlink()
        except Exception:
            pass
    return None


def _extract_docx_ooxml_fallback(docx_path: Path, doc_id: str) -> dict[str, Any]:
    """Zero-dependency Word document layout model when neither Office nor LibreOffice is installed."""
    doc = Document(str(docx_path))
    sec = doc.sections[0] if doc.sections else None
    page_w_pt = round(float(sec.page_width.pt), 1) if (sec and sec.page_width) else 595.3
    page_h_pt = round(float(sec.page_height.pt), 1) if (sec and sec.page_height) else 841.9
    m_top = round(float(sec.top_margin.pt), 1) if (sec and sec.top_margin) else 72.0
    m_bot = round(float(sec.bottom_margin.pt), 1) if (sec and sec.bottom_margin) else 72.0
    m_left = round(float(sec.left_margin.pt), 1) if (sec and sec.left_margin) else 72.0
    m_right = round(float(sec.right_margin.pt), 1) if (sec and sec.right_margin) else 72.0
    cols_num = 1
    try:
        cols_el = sec._sectPr.find(f"{{{_W_NS}}}cols") if sec is not None else None
        if cols_el is not None and cols_el.get(f"{{{_W_NS}}}num"):
            cols_num = max(1, min(3, int(cols_el.get(f"{{{_W_NS}}}num"))))
    except Exception:
        cols_num = 1

    rel_to_url: dict[str, str] = {}
    media_dir = DOC_ASSETS_DIR / doc_id / "media"
    img_idx = 0
    for rid, rel in doc.part.rels.items():
        if "image" in str(rel.reltype).lower():
            ext = Path(str(rel.target_ref)).suffix.lower() or ".png"
            if ext in (".emf", ".wmf"):
                continue
            img_idx += 1
            fname = f"fig_{img_idx}{ext}"
            if (media_dir / fname).exists():
                rel_to_url[rid] = f"/api/doc-assets/{doc_id}/media/{fname}"

    para_map = {p._p: p for p in doc.paragraphs}
    table_map = {t._tbl: t for t in doc.tables}
    blocks: list[dict[str, Any]] = []
    headings: list[dict[str, Any]] = []
    align_map = {0: "left", 1: "center", 2: "right", 3: "justify"}

    for body_idx, child in enumerate(doc.element.body):
        ctag = _local_tag(child)
        if ctag == "p":
            p = para_map.get(child)
            style_name = p.style.name if (p and p.style) else ""
            role, lvl = _detect_docx_heading_or_title(child, style_name)
            txt, inline_imgs, _, _ = _extract_docx_paragraph(child, rel_to_url, is_heading=(role in ("title", "heading")))
            # Check explicit page break inside runs
            has_page_break = any(
                br.get(f"{{{_W_NS}}}type") == "page" for br in child.findall(f".//{{{_W_NS}}}br")
            )
            if has_page_break:
                blocks.append({"id": f"wb-pb-{body_idx}", "kind": "page_break"})
            for u in inline_imgs:
                blocks.append({"id": f"wb-img-{body_idx}-{len(blocks)}", "kind": "image", "url": u})
            if not txt:
                continue
            al = "left"
            try:
                if p is not None and p.alignment is not None:
                    al = align_map.get(int(p.alignment), "left")
            except Exception:
                pass
            blk_id = f"wb-{body_idx}"
            if role == "title":
                blocks.append({"id": blk_id, "kind": "title", "text": re.sub(r"\*+", "", txt).strip(), "align": al or "center"})
            elif role == "heading":
                clean_h = re.sub(r"\*+", "", txt).strip()
                blocks.append({"id": blk_id, "kind": "heading", "level": lvl, "text": clean_h, "align": al})
                headings.append({"id": blk_id, "level": lvl, "title": clean_h})
            else:
                blocks.append({"id": blk_id, "kind": "paragraph", "text": txt, "align": al})
        elif ctag == "tbl":
            tbl = table_map.get(child)
            if not tbl:
                continue
            rows = [[re.sub(r"\s*\n+\s*", " ", cell.text.strip()) for cell in row.cells] for row in tbl.rows]
            if rows:
                blocks.append({"id": f"wb-tbl-{body_idx}", "kind": "table", "rows": rows})

    return {
        "ok": True,
        "mode": "ooxml_fallback",
        "file_path": str(docx_path),
        "page_setup": {
            "width_pt": page_w_pt,
            "height_pt": page_h_pt,
            "margin_top": m_top,
            "margin_bottom": m_bot,
            "margin_left": m_left,
            "margin_right": m_right,
            "columns": cols_num,
        },
        "blocks": blocks,
        "headings": headings[:60],
    }


def get_word_reader_info(
    doc_id: str,
    title: str = "",
    revised_text: str | None = None,
    force_refresh: bool = False,
) -> dict[str, Any]:
    """Build or load a cached whole-document faithful Word preview (native Word/WPS/LibreOffice PDF pages
    when available, with automatic zero-dependency OOXML structured page fallback)."""
    safe_id = re.sub(r"[^A-Za-z0-9_-]", "", doc_id or "")
    if not safe_id:
        raise FileNotFoundError("未提供有效的 Word 文档标识")
    asset_dir = DOC_ASSETS_DIR / safe_id
    src_docx = asset_dir / "source.docx"
    if not src_docx.exists():
        raise FileNotFoundError(f"原版 Word 文件不存在：{safe_id}")

    map_path = asset_dir / "source_map.json"
    orig_content = ""
    orig_title = title or src_docx.stem
    if map_path.exists():
        try:
            sm = json.loads(map_path.read_text(encoding="utf-8"))
            orig_content = str(sm.get("orig_content") or "")
            if sm.get("orig_title"):
                orig_title = str(sm["orig_title"])
        except Exception:
            pass

    rev_norm = (revised_text or "").replace("\r\n", "\n").strip()
    orig_norm = orig_content.replace("\r\n", "\n").strip()
    has_changes = bool(revised_text is not None and orig_norm and rev_norm != orig_norm)

    if not has_changes:
        preview_key = "orig"
        target_docx = src_docx
    else:
        sig = hashlib.sha1(f"{title}\n{rev_norm}".encode("utf-8", errors="ignore")).hexdigest()[:10]
        preview_key = f"rev_{sig}"
        target_docx = asset_dir / f"preview_{preview_key}.docx"
        if force_refresh or not target_docx.exists():
            patched_bytes = export_docx_bytes(
                title=title or orig_title,
                revised_text=revised_text or "",
                track_changes=False,
                doc_id=safe_id,
            )
            target_docx.write_bytes(patched_bytes)

    preview_pdf = asset_dir / f"preview_{preview_key}.pdf"
    converter_used = "cached"
    if force_refresh or not preview_pdf.exists() or preview_pdf.stat().st_size < 200:
        conv = _convert_docx_to_pdf_native(target_docx, preview_pdf)
        if conv:
            converter_used = conv
            # Prune old revision preview caches (keep `orig` + latest 2)
            try:
                old_revs = sorted(
                    [p for p in asset_dir.glob("preview_rev_*.pdf") if p != preview_pdf],
                    key=lambda p: p.stat().st_mtime,
                    reverse=True,
                )
                for old_p in old_revs[2:]:
                    old_p.unlink(missing_ok=True)
                    old_p.with_suffix(".docx").unlink(missing_ok=True)
            except Exception:
                pass

    if preview_pdf.exists() and preview_pdf.stat().st_size >= 200:
        info = get_pdf_reader_info(preview_pdf)
        return {
            **info,
            "mode": "pdf_pages",
            "title": title or orig_title or info.get("title") or src_docx.stem,
            "preview_key": preview_key,
            "converter": converter_used,
            "has_changes": has_changes,
            "file_path": str(src_docx),
        }

    # Zero-dependency fallback when neither Word/WPS nor LibreOffice is present
    fb = _extract_docx_ooxml_fallback(target_docx, safe_id)
    fb["title"] = title or orig_title or src_docx.stem
    fb["preview_key"] = preview_key
    fb["has_changes"] = has_changes
    fb["file_path"] = str(src_docx)
    return fb


def render_word_preview_page_png(doc_id: str, preview_key: str = "orig", page_num: int = 1, dpi: int = 175) -> bytes:
    safe_id = re.sub(r"[^A-Za-z0-9_-]", "", doc_id or "")
    safe_key = re.sub(r"[^A-Za-z0-9_-]", "", preview_key or "orig") or "orig"
    pdf_path = DOC_ASSETS_DIR / safe_id / f"preview_{safe_key}.pdf"
    if not pdf_path.exists():
        # Auto-generate original preview on demand
        get_word_reader_info(safe_id)
    if not pdf_path.exists():
        raise FileNotFoundError("Word 分页预览尚未生成")
    return render_pdf_page_png(pdf_path, page_num=page_num, dpi=dpi)


def get_export_capabilities() -> dict[str, Any]:
    """Fast (<2ms), zero-side-effect probe of local native export engines (Word/WPS/LibreOffice & optional TeX)."""
    word_engine: str | None = None
    if os.name == "nt":
        try:
            import winreg

            for prog_id, label in (
                ("Word.Application", "word_com"),
                ("KWPS.Application", "wps_com"),
                ("WPS.Application", "wps_com"),
            ):
                try:
                    with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, prog_id):
                        word_engine = label
                        break
                except OSError:
                    continue
        except Exception:
            pass

    if not word_engine:
        soffice = shutil.which("soffice") or shutil.which("libreoffice")
        if not soffice and os.name == "nt":
            for cand in (
                r"C:\Program Files\LibreOffice\program\soffice.exe",
                r"C:\Program Files (x86)\LibreOffice\program\soffice.exe",
            ):
                if Path(cand).exists():
                    soffice = cand
                    break
        if soffice:
            word_engine = "libreoffice"

    tex_compiler: str | None = None
    for cmd in ("xelatex", "pdflatex", "lualatex", "tectonic"):
        if shutil.which(cmd):
            tex_compiler = cmd
            break

    return {
        "word_to_pdf_engine": word_engine,
        "has_word_to_pdf": bool(word_engine),
        "tex_compiler": tex_compiler,
        "has_tex_compiler": bool(tex_compiler),
    }


def export_docx_to_pdf_bytes(
    title: str,
    revised_text: str,
    doc_id: str | None = None,
    original_text: str | None = None,
    track_changes: bool = False,
    author: str = "PaperHarness Co-Author",
    source_type: str = "",
    workspace_root: str | None = None,
) -> bytes:
    """Export a Word (`.docx`) paper directly to a 1:1 paginated PDF using the isolated Word/WPS/LibreOffice engine.
    - For an imported `.docx` without Track Changes, reuses `get_word_reader_info()` so cached 1:1 previews export
      instantly while preserving exact original Word typography, columns, tables, figures, OMML equations & bookmarks.
    - Also supports exporting tracked `.docx` or non-`.docx` manuscripts through a temporary `.docx` conversion.
    """
    safe_id = re.sub(r"[^A-Za-z0-9_-]", "", doc_id or "")
    has_src_docx = bool(safe_id and (DOC_ASSETS_DIR / safe_id / "source.docx").exists())

    if has_src_docx and not track_changes:
        info = get_word_reader_info(
            doc_id=safe_id,
            title=title,
            revised_text=revised_text,
            force_refresh=False,
        )
        if info.get("mode") == "pdf_pages":
            pdf_path = DOC_ASSETS_DIR / safe_id / f"preview_{info['preview_key']}.pdf"
            if pdf_path.exists() and pdf_path.stat().st_size >= 200:
                return pdf_path.read_bytes()
        raise RuntimeError(
            "本机未检测到 Microsoft Word / WPS / LibreOffice，无法将 Word 转为 1:1 原排版 PDF。"
            "建议先选择原格式 .docx 导出，再在 Word 或 WPS 中另存为 PDF。"
        )

    docx_bytes = export_docx_bytes(
        title=title,
        revised_text=revised_text,
        original_text=original_text,
        track_changes=track_changes,
        author=author,
        doc_id=safe_id or None,
        source_type=source_type,
        workspace_root=workspace_root,
    )
    with tempfile.TemporaryDirectory(prefix="ph_docx2pdf_") as tmpdir:
        td = Path(tmpdir)
        in_docx = td / "manuscript.docx"
        out_pdf = td / "manuscript.pdf"
        in_docx.write_bytes(docx_bytes)
        conv = _convert_docx_to_pdf_native(in_docx, out_pdf)
        if conv and out_pdf.exists() and out_pdf.stat().st_size >= 200:
            return out_pdf.read_bytes()
    raise RuntimeError(
        "本机未检测到 Microsoft Word / WPS / LibreOffice，无法直接生成 Word 排版 PDF。"
        "建议导出 .docx 后在 Word 或 WPS 中另存为 PDF。"
    )


def import_arxiv_paper(arxiv_id: str) -> dict[str, Any]:
    """Fetch arXiv LaTeXML HTML preserving math formulas via existing paper_io logic."""
    import requests
    from bs4 import BeautifulSoup

    m = ARXIV_RE.match(arxiv_id.strip())
    aid = m.group(1) if m else arxiv_id.strip()
    headers = {"User-Agent": "PaperHarness/0.1"}
    raw_html = None
    for url in [f"https://arxiv.org/html/{aid}", f"https://ar5iv.labs.arxiv.org/html/{aid}"]:
        try:
            r = requests.get(url, headers=headers, timeout=35, allow_redirects=True)
            if r.status_code == 200 and "ltx_document" in r.text[:60000]:
                raw_html = r.content
                break
        except Exception:
            continue
    if raw_html is None:
        raise ValueError(f"Could not fetch LaTeXML HTML for arXiv:{aid}. Please upload the PDF or .tex file.")

    soup = BeautifulSoup(raw_html, "html.parser")
    title_el = soup.find(class_="ltx_title_document")
    title = title_el.get_text(" ", strip=True) if title_el else f"arXiv:{aid}"

    def node_to_md(node) -> str:
        for mm in node.find_all("math"):
            tex = (mm.get("alttext") or mm.get_text(" ", strip=True)).strip()
            disp = mm.get("display") == "block"
            mm.replace_with(f"\n\n$${tex}$$\n\n" if disp else f" ${tex}$ ")
        for tag in node.find_all(class_=re.compile(r"\bltx_note_outer\b")):
            tag.decompose()
        txt = node.get_text(" ", strip=True)
        txt = re.sub(r"\s+([,.;:!?\)])", r"\1", txt)
        txt = re.sub(r"\(\s+", "(", txt)
        txt = re.sub(r"[ \t]{2,}", " ", txt)
        return txt.strip()

    md_parts: list[str] = []
    abs_div = soup.find(class_="ltx_abstract")
    if abs_div:
        md_parts.append("## Abstract")
        for p in abs_div.find_all("p", class_="ltx_p"):
            t = node_to_md(p)
            if t:
                md_parts.append(t)

    for sec in soup.find_all("section", class_=["ltx_section", "ltx_appendix"]):
        h = sec.find(["h2", "h3", "h4"], class_="ltx_title")
        head = h.get_text(" ", strip=True) if h else "Section"
        if re.search(r"^references$|^bibliography$", head, re.I):
            continue
        md_parts.append(f"## {head}")
        for el in sec.find_all(["h3", "h4", "p"], recursive=True):
            cls = el.get("class") or []
            if "ltx_title_subsection" in cls:
                md_parts.append(f"### {el.get_text(' ', strip=True)}")
            elif el.name == "p" and "ltx_p" in cls:
                if el.find_parent(class_="ltx_bibliography"):
                    continue
                t = node_to_md(el)
                if len(t) >= 12:
                    md_parts.append(t)

    content = "\n\n".join(md_parts)
    return {
        "title": title,
        "source_type": "arxiv",
        "filename": f"arxiv_{aid}.md",
        "content": content,
        "outline": parse_outline(content, "markdown"),
    }


# ---------- Export: Lossless Format-Preserving Word (.docx) + Native Track Changes ----------
_RPR_ORDER = [
    "rStyle", "rFonts", "b", "bCs", "i", "iCs", "caps", "smallCaps",
    "strike", "dstrike", "outline", "shadow", "emboss", "imprint",
    "noProof", "snapToGrid", "vanish", "webHidden", "color", "spacing",
    "w", "kern", "position", "sz", "szCs", "highlight", "u", "effect",
    "bdr", "shd", "fitText", "vertAlign", "rtl", "cs", "em", "lang",
    "eastAsianLayout", "specVanish", "oMath", "rPrChange",
]
_RPR_ORDER_MAP = {tag: idx for idx, tag in enumerate(_RPR_ORDER)}

_INLINE_MD_SPAN_RE = re.compile(
    r"(\*\*\*(?=\S)(.+?)(?<=\S)\*\*\*|\*\*(?=\S)(.+?)(?<=\S)\*\*|\*(?=\S)(.+?)(?<=\S)\*)"
)
_MATH_TOKEN_RE = re.compile(
    r"(?<!\\)("
    r"\$\$[\s\S]+?\$\$"
    r"|\\\[[\s\S]+?\\\]"
    r"|\\begin\{(equation|align|aligned|gather|multline)\*?\}[\s\S]+?\\end\{\2\*?\}"
    r"|\$[^$\n]+?\$"
    r"|\\\([\s\S]+?\\\)"
    r")"
)
_MD_TABLE_SEP_RE = re.compile(r"^\|\s*:?-{2,}:?\s*(?:\|\s*:?-{2,}:?\s*)*\|?$")
_MD_IMG_ONLY_RE = re.compile(r"^!\[[^\]]*\]\(([^)\s]+)\)$")
_DOC_ASSET_ID_RE = re.compile(r"/api/doc-assets/(docx-[A-Za-z0-9_-]+)/")


def _make_run_xml(
    text: str,
    font_name: str = "Times New Roman",
    font_size_half_pt: int = 22,
    bold: bool = False,
    italic: bool = False,
    va: str = "",
) -> OxmlElement:
    r = OxmlElement("w:r")
    rPr = OxmlElement("w:rPr")
    rFonts = OxmlElement("w:rFonts")
    rFonts.set(qn("w:ascii"), font_name)
    rFonts.set(qn("w:hAnsi"), font_name)
    rFonts.set(qn("w:eastAsia"), "SimSun")
    rPr.append(rFonts)
    if bold:
        rPr.append(OxmlElement("w:b"))
    if italic:
        rPr.append(OxmlElement("w:i"))
    sz = OxmlElement("w:sz")
    sz.set(qn("w:val"), str(font_size_half_pt))
    rPr.append(sz)
    sz_cs = OxmlElement("w:szCs")
    sz_cs.set(qn("w:val"), str(font_size_half_pt))
    rPr.append(sz_cs)
    if va in ("superscript", "subscript"):
        va_el = OxmlElement("w:vertAlign")
        va_el.set(qn("w:val"), va)
        rPr.append(va_el)
    r.append(rPr)
    _append_text_segments_to_run(r, text, deleted=False)
    return r


def _append_text_segments_to_run(r_el: etree._Element, text: str, deleted: bool = False) -> None:
    """Append text into a `<w:r>` cleanly converting `\\t` -> `<w:tab/>` and `\\n` -> `<w:br/>`."""
    t_tag = f"{{{_W_NS}}}delText" if deleted else f"{{{_W_NS}}}t"
    parts = re.split(r"(\t|\n)", text)
    for part in parts:
        if not part:
            continue
        if part == "\t":
            r_el.append(etree.Element(f"{{{_W_NS}}}tab"))
        elif part == "\n":
            r_el.append(etree.Element(f"{{{_W_NS}}}br"))
        else:
            t_el = etree.Element(t_tag)
            t_el.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
            t_el.text = part
            r_el.append(t_el)


def _insert_rpr_child_ordered(rPr: etree._Element, child: etree._Element) -> None:
    ctag = _local_tag(child)
    target_ord = _RPR_ORDER_MAP.get(ctag, 999)
    for idx, existing in enumerate(list(rPr)):
        if _RPR_ORDER_MAP.get(_local_tag(existing), 999) > target_ord:
            rPr.insert(idx, child)
            return
    rPr.append(child)


def _derive_rpr(
    base_rPr: etree._Element | None,
    bold: bool | None = None,
    italic: bool | None = None,
    va: str | None = None,
) -> etree._Element | None:
    """Clone `base_rPr` (preserving original fonts, sizes, colors, template style inheritance)
    and apply only requested bold / italic / vertAlign deltas in strict OOXML schema order."""
    need_clone = base_rPr is not None or bold is True or italic is True or bool(va)
    if not need_clone:
        return None
    rPr = copy.deepcopy(base_rPr) if base_rPr is not None else etree.Element(f"{{{_W_NS}}}rPr")

    if bold is not None:
        for btag in ("b", "bCs"):
            existing = rPr.find(f"{{{_W_NS}}}{btag}")
            if bold:
                if existing is None:
                    _insert_rpr_child_ordered(rPr, etree.Element(f"{{{_W_NS}}}{btag}"))
                else:
                    existing.attrib.pop(f"{{{_W_NS}}}val", None)
            elif existing is not None:
                rPr.remove(existing)

    if italic is not None:
        for itag in ("i", "iCs"):
            existing = rPr.find(f"{{{_W_NS}}}{itag}")
            if italic:
                if existing is None:
                    _insert_rpr_child_ordered(rPr, etree.Element(f"{{{_W_NS}}}{itag}"))
                else:
                    existing.attrib.pop(f"{{{_W_NS}}}val", None)
            elif existing is not None:
                rPr.remove(existing)

    if va is not None:
        existing_va = rPr.find(f"{{{_W_NS}}}vertAlign")
        if va in ("superscript", "subscript"):
            if existing_va is None:
                existing_va = etree.Element(f"{{{_W_NS}}}vertAlign")
                _insert_rpr_child_ordered(rPr, existing_va)
            existing_va.set(f"{{{_W_NS}}}val", va)
        elif existing_va is not None:
            rPr.remove(existing_va)

    return rPr if len(rPr) > 0 else None


def _build_run_from_rpr(text: str, rPr: etree._Element | None, deleted: bool = False) -> etree._Element:
    r = etree.Element(f"{{{_W_NS}}}r")
    if rPr is not None and len(rPr) > 0:
        r.append(copy.deepcopy(rPr))
    _append_text_segments_to_run(r, text, deleted=deleted)
    return r


def _make_rev_wrapper(tag: str, rev_id: int, author: str, ts: str) -> etree._Element:
    el = etree.Element(f"{{{_W_NS}}}{tag}")
    el.set(f"{{{_W_NS}}}id", str(rev_id))
    el.set(f"{{{_W_NS}}}author", author)
    el.set(f"{{{_W_NS}}}date", ts)
    return el


def _mark_ppr_revision(p_el: etree._Element, tag: str, rev_id: int, author: str, ts: str) -> None:
    """Attach `<w:ins/>` or `<w:del/>` to `<w:pPr><w:rPr>` in strict OOXML order (before `<w:sectPr>`)."""
    pPr = p_el.find(f"{{{_W_NS}}}pPr")
    if pPr is None:
        pPr = etree.Element(f"{{{_W_NS}}}pPr")
        p_el.insert(0, pPr)
    p_rPr = pPr.find(f"{{{_W_NS}}}rPr")
    if p_rPr is None:
        p_rPr = etree.Element(f"{{{_W_NS}}}rPr")
        inserted = False
        for idx, ch in enumerate(list(pPr)):
            if _local_tag(ch) in ("sectPr", "pPrChange"):
                pPr.insert(idx, p_rPr)
                inserted = True
                break
        if not inserted:
            pPr.append(p_rPr)
    p_rPr.append(_make_rev_wrapper(tag, rev_id, author, ts))


def _rpr_signature(rPr: etree._Element | None) -> bytes:
    return etree.tostring(rPr) if (rPr is not None and len(rPr) > 0) else b""


def _append_coalesced_run(container: etree._Element, text: str, rPr: etree._Element | None, deleted: bool = False) -> None:
    """Append text run to `container`, coalescing with the previous `<w:r>` when `<w:rPr>` matches identically."""
    if not text:
        return
    if len(container) > 0:
        prev = container[-1]
        if _local_tag(prev) == "r":
            prev_has_special = any(
                _local_tag(c) not in ("rPr", "t", "delText", "tab", "br")
                for c in prev
            )
            if not prev_has_special:
                prev_rPr = prev.find(f"{{{_W_NS}}}rPr")
                if _rpr_signature(prev_rPr) == _rpr_signature(rPr):
                    _append_text_segments_to_run(prev, text, deleted=deleted)
                    return
    container.append(_build_run_from_rpr(text, rPr, deleted=deleted))


def _tokenize_for_diff(text: str) -> list[str]:
    return re.findall(r"\s+|[\u4e00-\u9fff]|[A-Za-z0-9]+|[^\s\u4e00-\u9fffA-Za-z0-9]", text)


def _norm_math_key(tex: str) -> str:
    return re.sub(r"\s+", "", (tex or "").strip())


def _is_md_table_block(block: str) -> bool:
    lines = [ln.strip() for ln in (block or "").strip().splitlines() if ln.strip()]
    return len(lines) >= 2 and lines[0].startswith("|") and bool(_MD_TABLE_SEP_RE.match(lines[1]))


def _parse_md_table_rows(block: str) -> list[list[str]]:
    """Parse a Markdown pipe table back into 2D cell strings (unescaping `\\|`)."""
    lines = [ln.strip() for ln in (block or "").strip().splitlines() if ln.strip()]
    rows: list[list[str]] = []
    for idx, ln in enumerate(lines):
        if idx == 1 and _MD_TABLE_SEP_RE.match(ln):
            continue
        inner = ln[1:] if ln.startswith("|") else ln
        if inner.endswith("|") and not inner.endswith("\\|"):
            inner = inner[:-1]
        cells = [c.strip().replace("\\|", "|") for c in re.split(r"(?<!\\)\|", inner)]
        rows.append(cells)
    return rows


def _parse_markdown_to_docx_tokens(text: str, is_heading: bool = False) -> list[dict[str, Any]]:
    """Parse revised paragraph text into diffable styled tokens (text, script, math)."""
    src = text or ""
    if is_heading:
        src = re.sub(r"^#{1,6}\s+", "", src.strip())

    out: list[dict[str, Any]] = []

    def _emit_styled_plain(chunk: str) -> None:
        if not chunk:
            return
        if is_heading:
            for tok in _tokenize_for_diff(chunk):
                out.append({"kind": "text", "text": tok, "bold": False, "italic": False, "key": tok})
            return
        pos = 0
        for m in _INLINE_MD_SPAN_RE.finditer(chunk):
            if m.start() > pos:
                for tok in _tokenize_for_diff(chunk[pos : m.start()]):
                    out.append({"kind": "text", "text": tok, "bold": False, "italic": False, "key": tok})
            if m.group(2) is not None:
                b, it, inner = True, True, m.group(2)
            elif m.group(3) is not None:
                b, it, inner = True, False, m.group(3)
            else:
                b, it, inner = False, True, m.group(4) or ""
            for tok in _tokenize_for_diff(inner):
                out.append({"kind": "text", "text": tok, "bold": b, "italic": it, "key": tok})
            pos = m.end()
        if pos < len(chunk):
            for tok in _tokenize_for_diff(chunk[pos:]):
                out.append({"kind": "text", "text": tok, "bold": False, "italic": False, "key": tok})

    last = 0
    for m in _MATH_TOKEN_RE.finditer(src):
        if m.start() > last:
            _emit_styled_plain(src[last : m.start()])
        tok = m.group(1)
        if tok.startswith("$$") and tok.endswith("$$"):
            inner = tok[2:-2].strip()
            out.append({"kind": "math", "display": True, "latex": inner, "key": f"\uE010MATH:D:{_norm_math_key(inner)}\uE011"})
        elif tok.startswith(r"\[") and tok.endswith(r"\]"):
            inner = tok[2:-2].strip()
            out.append({"kind": "math", "display": True, "latex": inner, "key": f"\uE010MATH:D:{_norm_math_key(inner)}\uE011"})
        elif tok.startswith(r"\begin{"):
            m_env = re.fullmatch(r"\\begin\{(equation|align|aligned|gather|multline)\*?\}([\s\S]+?)\\end\{\1\*?\}", tok)
            env_name = m_env.group(1) if m_env else "equation"
            inner = (m_env.group(2) if m_env else tok).strip()
            if env_name in ("align", "aligned"):
                inner = f"\\begin{{aligned}}{inner}\\end{{aligned}}"
            out.append({"kind": "math", "display": True, "latex": inner, "key": f"\uE010MATH:D:{_norm_math_key(inner)}\uE011"})
        elif tok.startswith(r"\(") and tok.endswith(r"\)"):
            inner = tok[2:-2].strip()
            out.append({"kind": "math", "display": False, "latex": inner, "key": f"\uE010MATH:I:{_norm_math_key(inner)}\uE011"})
        else:
            inner = tok[1:-1]
            m_sup = re.fullmatch(r"\^\{([^\\{}]{1,16})\}", inner.strip())
            m_sub = re.fullmatch(r"_\{([^\\{}]{1,16})\}", inner.strip())
            if m_sup:
                val = m_sup.group(1)
                out.append({"kind": "script", "va": "superscript", "text": val, "key": f"\uE012VA:superscript:{val.strip()}\uE013"})
            elif m_sub:
                val = m_sub.group(1)
                out.append({"kind": "script", "va": "subscript", "text": val, "key": f"\uE012VA:subscript:{val.strip()}\uE013"})
            else:
                out.append({"kind": "math", "display": False, "latex": inner.strip(), "key": f"\uE010MATH:I:{_norm_math_key(inner)}\uE011"})
        last = m.end()

    if last < len(src):
        _emit_styled_plain(src[last:])

    return out


def _extract_rpr_flags(rPr: etree._Element | None) -> tuple[bool, bool, str]:
    if rPr is None:
        return False, False, ""
    b_el = rPr.find(f"{{{_W_NS}}}b")
    i_el = rPr.find(f"{{{_W_NS}}}i")
    is_b = b_el is not None and str(b_el.get(f"{{{_W_NS}}}val", "1")).lower() not in ("0", "false")
    is_i = i_el is not None and str(i_el.get(f"{{{_W_NS}}}val", "1")).lower() not in ("0", "false")
    va_el = rPr.find(f"{{{_W_NS}}}vertAlign")
    va_val = va_el.get(f"{{{_W_NS}}}val") if va_el is not None else ""
    return is_b, is_i, va_val


def _rpr_font_pt(rPr: etree._Element | None, default_pt: float = 10.5) -> float:
    if rPr is not None:
        sz = rPr.find(f"{{{_W_NS}}}sz")
        if sz is not None:
            try:
                val = int(sz.get(f"{{{_W_NS}}}val", "0"))
                if val > 0:
                    return val / 2.0
            except Exception:
                pass
    return default_pt


def _decompose_docx_paragraph(p_el: etree._Element) -> tuple[list[dict[str, Any]], dict[int, list[etree._Element]], etree._Element | None]:
    """Decompose an existing `<w:p>` (excluding `<w:pPr>`) into:
    - `orig_toks`: diffable tokens carrying original `<w:rPr>`, intact `<m:oMath>`, intact Word fields & hyperlinks
    - `anchors_at`: zero-width anchored XML elements (drawings, floating figures, footnotes, bookmarks, page breaks)
      indexed by token offset so they NEVER disappear when prose is edited
    - `dominant_rPr`: the paragraph's dominant body run properties (None if runs cleanly inherit from style)
    """
    orig_toks: list[dict[str, Any]] = []
    anchors_at: dict[int, list[etree._Element]] = {}
    rpr_weights: dict[bytes, tuple[int, etree._Element | None]] = {}
    group_counter = [0]

    def _add_anchor(node: etree._Element) -> None:
        anchors_at.setdefault(len(orig_toks), []).append(copy.deepcopy(node))

    def _record_rpr(rPr: etree._Element | None, weight: int, va_val: str) -> None:
        if va_val in ("superscript", "subscript") or weight <= 0:
            return
        sig = _rpr_signature(rPr)
        prev_w, _ = rpr_weights.get(sig, (0, rPr))
        rpr_weights[sig] = (prev_w + weight, rPr)

    def _emit_run(r_el: etree._Element) -> None:
        rPr = r_el.find(f"{{{_W_NS}}}rPr")
        rPr_cp = copy.deepcopy(rPr) if rPr is not None else None
        is_b, is_i, va_val = _extract_rpr_flags(rPr_cp)
        text_buf: list[str] = []

        def _flush_text() -> None:
            if not text_buf:
                return
            chunk = "".join(text_buf)
            text_buf.clear()
            if va_val in ("superscript", "subscript") and chunk.strip() and len(chunk.strip()) <= 16:
                m = re.match(r"^(\s*)([\s\S]*?)(\s*)$", chunk)
                lead, core, trail = (m.group(1), m.group(2), m.group(3)) if m else ("", chunk.strip(), "")
                if lead:
                    orig_toks.append({"kind": "text", "text": lead, "key": lead, "rPr": rPr_cp, "bold": is_b, "italic": is_i, "va": ""})
                orig_toks.append({
                    "kind": "script",
                    "va": va_val,
                    "text": core,
                    "key": f"\uE012VA:{va_val}:{core.strip()}\uE013",
                    "rPr": rPr_cp,
                })
                if trail:
                    orig_toks.append({"kind": "text", "text": trail, "key": trail, "rPr": rPr_cp, "bold": is_b, "italic": is_i, "va": ""})
                return
            _record_rpr(rPr_cp, len(chunk.strip()), va_val)
            for tok in _tokenize_for_diff(chunk):
                orig_toks.append({
                    "kind": "text",
                    "text": tok,
                    "key": tok,
                    "rPr": rPr_cp,
                    "bold": is_b,
                    "italic": is_i,
                    "va": va_val,
                })

        for ch in r_el:
            ct = _local_tag(ch)
            if ct == "rPr":
                continue
            if ct == "t":
                text_buf.append(ch.text or "")
            elif ct == "tab":
                text_buf.append("\t")
            elif ct == "br":
                br_type = ch.get(f"{{{_W_NS}}}type", "")
                if br_type in ("page", "column"):
                    _flush_text()
                    wrapper = etree.Element(f"{{{_W_NS}}}r")
                    if rPr_cp is not None:
                        wrapper.append(copy.deepcopy(rPr_cp))
                    wrapper.append(copy.deepcopy(ch))
                    _add_anchor(wrapper)
                else:
                    text_buf.append("\n")
            else:
                # drawing, pict, AlternateContent, object (MathType/OLE), footnoteReference, endnoteReference, etc.
                _flush_text()
                wrapper = etree.Element(f"{{{_W_NS}}}r")
                if rPr_cp is not None:
                    wrapper.append(copy.deepcopy(rPr_cp))
                wrapper.append(copy.deepcopy(ch))
                _add_anchor(wrapper)
        _flush_text()

    def _emit_atomic_field(vis_text: str, nodes: list[etree._Element], first_rPr: etree._Element | None) -> None:
        if not vis_text:
            for nd in nodes:
                _add_anchor(nd)
            return
        group_counter[0] += 1
        gid = group_counter[0]
        toks = _tokenize_for_diff(vis_text)
        for ti, tok in enumerate(toks):
            orig_toks.append({
                "kind": "field",
                "text": tok,
                "key": tok,
                "group_id": gid,
                "group_size": len(toks),
                "group_idx": ti,
                "nodes": [copy.deepcopy(n) for n in nodes] if ti == 0 else [],
                "rPr": copy.deepcopy(first_rPr) if first_rPr is not None else None,
            })

    def _walk_children(container: etree._Element) -> None:
        children = list(container)
        idx = 0
        while idx < len(children):
            node = children[idx]
            ntag = _local_tag(node)
            if ntag == "pPr":
                idx += 1
                continue

            # Detect complex Word field span: <w:r><w:fldChar w:fldCharType="begin"/></w:r> ... <w:fldChar w:fldCharType="end"/>
            if ntag == "r":
                fld_chars = node.findall(f"{{{_W_NS}}}fldChar")
                has_begin = any(fc.get(f"{{{_W_NS}}}fldCharType") == "begin" for fc in fld_chars)
                if has_begin:
                    depth = 0
                    in_result = False
                    f_nodes: list[etree._Element] = []
                    f_vis: list[str] = []
                    f_rPr: etree._Element | None = None
                    j = idx
                    while j < len(children):
                        cur = children[j]
                        f_nodes.append(cur)
                        if _local_tag(cur) == "r":
                            for fc in cur.findall(f"{{{_W_NS}}}fldChar"):
                                ft = fc.get(f"{{{_W_NS}}}fldCharType")
                                if ft == "begin":
                                    depth += 1
                                elif ft == "separate" and depth == 1:
                                    in_result = True
                                elif ft == "end":
                                    depth -= 1
                                    if depth <= 0:
                                        in_result = False
                            if in_result and depth == 1:
                                if f_rPr is None:
                                    f_rPr = cur.find(f"{{{_W_NS}}}rPr")
                                for t_el in cur.findall(f"{{{_W_NS}}}t"):
                                    f_vis.append(t_el.text or "")
                        j += 1
                        if depth <= 0:
                            break
                    if depth <= 0:
                        _emit_atomic_field("".join(f_vis), f_nodes, f_rPr)
                        idx = j
                        continue
                    # Unclosed field -> fall through safely

            if ntag == "fldSimple":
                vis = "".join(t.text or "" for t in node.findall(f".//{{{_W_NS}}}t"))
                r0 = node.find(f".//{{{_W_NS}}}r")
                r0_rPr = r0.find(f"{{{_W_NS}}}rPr") if r0 is not None else None
                _emit_atomic_field(vis, [node], r0_rPr)
            elif ntag == "hyperlink":
                vis = "".join(t.text or "" for t in node.findall(f".//{{{_W_NS}}}t"))
                r0 = node.find(f".//{{{_W_NS}}}r")
                r0_rPr = r0.find(f"{{{_W_NS}}}rPr") if r0 is not None else None
                _emit_atomic_field(vis, [node], r0_rPr)
            elif ntag == "oMathPara":
                tex = re.sub(r"\s*\n+\s*", " ", _omml_to_latex(node).strip()).strip()
                if tex:
                    orig_toks.append({
                        "kind": "math",
                        "display": True,
                        "latex": tex,
                        "key": f"\uE010MATH:D:{_norm_math_key(tex)}\uE011",
                        "node": copy.deepcopy(node),
                    })
                else:
                    _add_anchor(node)
            elif ntag == "oMath":
                tex = re.sub(r"\s*\n+\s*", " ", _omml_to_latex(node).strip()).strip()
                if tex:
                    orig_toks.append({
                        "kind": "math",
                        "display": False,
                        "latex": tex,
                        "key": f"\uE010MATH:I:{_norm_math_key(tex)}\uE011",
                        "node": copy.deepcopy(node),
                    })
                else:
                    _add_anchor(node)
            elif ntag == "r":
                _emit_run(node)
            elif ntag in ("ins", "smartTag"):
                _walk_children(node)
            elif ntag == "sdt":
                sdt_c = node.find(f"{{{_W_NS}}}sdtContent")
                if sdt_c is not None:
                    vis = "".join(t.text or "" for t in sdt_c.findall(f".//{{{_W_NS}}}t"))
                    if vis and len(vis) <= 80:
                        r0 = sdt_c.find(f".//{{{_W_NS}}}r")
                        r0_rPr = r0.find(f"{{{_W_NS}}}rPr") if r0 is not None else None
                        _emit_atomic_field(vis, [node], r0_rPr)
                    else:
                        _walk_children(sdt_c)
            elif ntag == "proofErr":
                pass  # Regenerated automatically by Word
            else:
                # bookmarkStart, bookmarkEnd, commentRangeStart, commentRangeEnd, pre-existing w:del, etc.
                _add_anchor(node)
            idx += 1

    _walk_children(p_el)

    dominant_rPr: etree._Element | None = None
    if rpr_weights:
        _, best_rPr = max(rpr_weights.values(), key=lambda pair: pair[0])
        dominant_rPr = copy.deepcopy(best_rPr) if best_rPr is not None else None

    return orig_toks, anchors_at, dominant_rPr


def _patch_docx_paragraph_in_place(
    p_el: etree._Element,
    new_md: str,
    is_heading: bool,
    track_changes: bool,
    author: str,
    ts: str,
    rev_id_box: list[int],
    fallback_rPr: etree._Element | None = None,
    default_font_pt: float = 10.5,
) -> bool:
    """Surgically update `<w:p>` text while preserving `<w:pPr>`, original `<w:rPr>` fonts/sizes/colors,
    untouched `<m:oMath>` equations, complex Word fields/citations, hyperlinks, drawings, footnotes & bookmarks."""
    from backend.services.latex_to_omml import latex_to_docx_omml

    orig_toks, anchors_at, dominant_rPr = _decompose_docx_paragraph(p_el)
    base_dom_rPr = dominant_rPr if dominant_rPr is not None else fallback_rPr
    para_font_pt = _rpr_font_pt(base_dom_rPr, default_pt=default_font_pt)

    # Preserve leading / trailing whitespace runs that import `.strip()` removed so we never emit bogus `<w:del>` spaces
    lead_n = 0
    while lead_n < len(orig_toks) and orig_toks[lead_n]["kind"] == "text" and not orig_toks[lead_n]["text"].strip():
        lead_n += 1
    trail_start = len(orig_toks)
    while trail_start > lead_n and orig_toks[trail_start - 1]["kind"] == "text" and not orig_toks[trail_start - 1]["text"].strip():
        trail_start -= 1

    core_orig = orig_toks[lead_n:trail_start]
    rev_toks = _parse_markdown_to_docx_tokens(new_md.strip(), is_heading=is_heading)

    # Remove all children except <w:pPr>
    for ch in list(p_el):
        if _local_tag(ch) != "pPr":
            p_el.remove(ch)

    def _next_rev() -> int:
        rid = rev_id_box[0]
        rev_id_box[0] += 1
        return rid

    def _flush_anchors(idx_start: int, idx_end: int) -> None:
        for pos in range(idx_start, idx_end):
            for anc in anchors_at.get(pos, ()):
                p_el.append(anc)

    # Emit leading anchors & preserved leading whitespace
    for pos in range(0, lead_n):
        for anc in anchors_at.get(pos, ()):
            p_el.append(anc)
        _append_coalesced_run(p_el, orig_toks[pos]["text"], orig_toks[pos].get("rPr"), deleted=False)

    orig_keys = [t["key"] for t in core_orig]
    rev_keys = [t["key"] for t in rev_toks]
    sm = difflib.SequenceMatcher(None, orig_keys, rev_keys, autojunk=False)

    # Identify which field group_ids remain 100% intact across `equal` opcodes
    equal_orig_indices: set[int] = set()
    for tag, i1, i2, _j1, _j2 in sm.get_opcodes():
        if tag == "equal":
            equal_orig_indices.update(range(i1, i2))

    field_group_positions: dict[int, list[int]] = {}
    for ci, tok in enumerate(core_orig):
        if tok["kind"] == "field":
            field_group_positions.setdefault(tok["group_id"], []).append(ci)
    intact_field_groups = {
        gid for gid, pos_list in field_group_positions.items()
        if all(pi in equal_orig_indices for pi in pos_list)
    }

    def _pick_neighbor_rpr(i1: int, i2: int) -> etree._Element | None:
        for cand_idx in list(range(i1, i2)) + [i1 - 1, i2]:
            if 0 <= cand_idx < len(core_orig):
                tk = core_orig[cand_idx]
                if tk["kind"] in ("text", "field"):
                    cp = copy.deepcopy(tk.get("rPr")) if tk.get("rPr") is not None else None
                    # Strip vertAlign if neighbor was super/sub
                    if cp is not None:
                        va_el = cp.find(f"{{{_W_NS}}}vertAlign")
                        if va_el is not None:
                            cp.remove(va_el)
                    return cp
        return copy.deepcopy(base_dom_rPr) if base_dom_rPr is not None else None

    def _emit_deleted_slice(slice_orig: list[dict[str, Any]], offset_base: int) -> None:
        if not track_changes:
            _flush_anchors(lead_n + offset_base, lead_n + offset_base + len(slice_orig))
            return
        del_wrap: etree._Element | None = None
        for k, ot in enumerate(slice_orig):
            ancs = anchors_at.get(lead_n + offset_base + k)
            if ancs:
                if del_wrap is not None:
                    p_el.append(del_wrap)
                    del_wrap = None
                for anc in ancs:
                    p_el.append(anc)
            if del_wrap is None:
                del_wrap = _make_rev_wrapper("del", _next_rev(), author, ts)
            if ot["kind"] == "math":
                del_wrap.append(copy.deepcopy(ot["node"]))
            else:
                _append_coalesced_run(del_wrap, ot["text"], ot.get("rPr"), deleted=True)
        if del_wrap is not None:
            p_el.append(del_wrap)

    def _emit_inserted_slice(slice_rev: list[dict[str, Any]], base_rPr: etree._Element | None) -> None:
        container: etree._Element = _make_rev_wrapper("ins", _next_rev(), author, ts) if track_changes else p_el
        for rt in slice_rev:
            if rt["kind"] == "math":
                container.append(latex_to_docx_omml(rt["latex"], display=rt["display"], font_pt=para_font_pt))
            elif rt["kind"] == "script":
                rpr = _derive_rpr(base_rPr, va=rt["va"])
                _append_coalesced_run(container, rt["text"], rpr, deleted=False)
            else:
                if is_heading:
                    rpr = copy.deepcopy(base_rPr) if base_rPr is not None else None
                else:
                    base_b, base_i, _ = _extract_rpr_flags(base_rPr)
                    rpr = _derive_rpr(
                        base_rPr,
                        bold=True if rt["bold"] else (False if base_b else None),
                        italic=True if rt["italic"] else (False if base_i else None),
                    )
                _append_coalesced_run(container, rt["text"], rpr, deleted=False)
        if track_changes and len(container) > 0:
            p_el.append(container)

    had_change = False
    emitted_field_groups: set[int] = set()

    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            for offset in range(i2 - i1):
                oi = i1 + offset
                ri = j1 + offset
                for anc in anchors_at.get(lead_n + oi, ()):
                    p_el.append(anc)
                ot = core_orig[oi]
                rt = rev_toks[ri]
                if ot["kind"] == "math":
                    # 100% original untouched OMML XML!
                    p_el.append(copy.deepcopy(ot["node"]))
                elif ot["kind"] == "field":
                    gid = ot["group_id"]
                    if gid in intact_field_groups:
                        if gid not in emitted_field_groups:
                            emitted_field_groups.add(gid)
                            for nd in ot["nodes"]:
                                p_el.append(copy.deepcopy(nd))
                    else:
                        _append_coalesced_run(p_el, ot["text"], ot.get("rPr"), deleted=False)
                elif ot["kind"] == "script":
                    _append_coalesced_run(p_el, ot["text"], ot.get("rPr"), deleted=False)
                else:
                    # Normal text run: preserve exact original <w:rPr> unless user toggled bold/italic in body prose
                    if is_heading or (ot.get("bold", False) == rt.get("bold", False) and ot.get("italic", False) == rt.get("italic", False)):
                        _append_coalesced_run(p_el, ot["text"], ot.get("rPr"), deleted=False)
                    else:
                        had_change = True
                        new_rPr = _derive_rpr(ot.get("rPr"), bold=rt.get("bold", False), italic=rt.get("italic", False))
                        _append_coalesced_run(p_el, ot["text"], new_rPr, deleted=False)
        elif tag == "delete":
            had_change = True
            _emit_deleted_slice(core_orig[i1:i2], i1)
        elif tag == "insert":
            had_change = True
            _emit_inserted_slice(rev_toks[j1:j2], _pick_neighbor_rpr(i1, i1))
        elif tag == "replace":
            had_change = True
            nb_rpr = _pick_neighbor_rpr(i1, i2)
            _emit_deleted_slice(core_orig[i1:i2], i1)
            _emit_inserted_slice(rev_toks[j1:j2], nb_rpr)

    # Emit preserved trailing whitespace and trailing anchors
    for pos in range(trail_start, len(orig_toks)):
        for anc in anchors_at.get(pos, ()):
            p_el.append(anc)
        _append_coalesced_run(p_el, orig_toks[pos]["text"], orig_toks[pos].get("rPr"), deleted=False)
    for anc in anchors_at.get(len(orig_toks), ()):
        p_el.append(anc)

    return had_change


def _mark_docx_paragraph_deleted(p_el: etree._Element, author: str, ts: str, rev_id_box: list[int]) -> None:
    """Mark every text run in `<w:p>` as `<w:del>` (preserving `<w:pPr>`, `<w:sectPr>`, `<w:rPr>` & anchored drawings)."""
    orig_toks, anchors_at, _ = _decompose_docx_paragraph(p_el)
    for ch in list(p_el):
        if _local_tag(ch) != "pPr":
            p_el.remove(ch)

    def _next_rev() -> int:
        rid = rev_id_box[0]
        rev_id_box[0] += 1
        return rid

    del_wrap: etree._Element | None = None
    for idx, ot in enumerate(orig_toks):
        ancs = anchors_at.get(idx)
        if ancs:
            if del_wrap is not None:
                p_el.append(del_wrap)
                del_wrap = None
            for anc in ancs:
                p_el.append(anc)
        if del_wrap is None:
            del_wrap = _make_rev_wrapper("del", _next_rev(), author, ts)
        if ot["kind"] == "math":
            del_wrap.append(copy.deepcopy(ot["node"]))
        else:
            _append_coalesced_run(del_wrap, ot["text"], ot.get("rPr"), deleted=True)
    if del_wrap is not None:
        p_el.append(del_wrap)
    for anc in anchors_at.get(len(orig_toks), ()):
        p_el.append(anc)
    _mark_ppr_revision(p_el, "del", _next_rev(), author, ts)


def _create_cloned_paragraph_from_template(
    template_p: etree._Element | None,
    new_md: str,
    is_heading: bool,
    track_changes: bool,
    author: str,
    ts: str,
    rev_id_box: list[int],
    fallback_rPr: etree._Element | None = None,
) -> etree._Element:
    """Create a brand-new `<w:p>` cloning `<w:pPr>` (without `<w:sectPr>`/`<w:pageBreakBefore>`) and `<w:rPr>` from a sibling."""
    from backend.services.latex_to_omml import latex_to_docx_omml

    new_p = etree.Element(f"{{{_W_NS}}}p")
    cloned_rPr = fallback_rPr
    if template_p is not None:
        tpl_pPr = template_p.find(f"{{{_W_NS}}}pPr")
        if tpl_pPr is not None:
            pPr_cp = copy.deepcopy(tpl_pPr)
            for strip_tag in ("sectPr", "pageBreakBefore", "pPrChange"):
                st = pPr_cp.find(f"{{{_W_NS}}}{strip_tag}")
                if st is not None:
                    pPr_cp.remove(st)
            pr_rPr = pPr_cp.find(f"{{{_W_NS}}}rPr")
            if pr_rPr is not None:
                for rev_tag in ("ins", "del"):
                    rv = pr_rPr.find(f"{{{_W_NS}}}{rev_tag}")
                    if rv is not None:
                        pr_rPr.remove(rv)
            new_p.append(pPr_cp)
        _, _, dom_rPr = _decompose_docx_paragraph(template_p)
        if dom_rPr is not None:
            cloned_rPr = dom_rPr

    font_pt = _rpr_font_pt(cloned_rPr, default_pt=10.5)
    rev_toks = _parse_markdown_to_docx_tokens(new_md.strip(), is_heading=is_heading)

    def _next_rev() -> int:
        rid = rev_id_box[0]
        rev_id_box[0] += 1
        return rid

    if track_changes:
        _mark_ppr_revision(new_p, "ins", _next_rev(), author, ts)
        container = _make_rev_wrapper("ins", _next_rev(), author, ts)
    else:
        container = new_p

    for rt in rev_toks:
        if rt["kind"] == "math":
            container.append(latex_to_docx_omml(rt["latex"], display=rt["display"], font_pt=font_pt))
        elif rt["kind"] == "script":
            _append_coalesced_run(container, rt["text"], _derive_rpr(cloned_rPr, va=rt["va"]), deleted=False)
        else:
            rpr = (
                copy.deepcopy(cloned_rPr)
                if is_heading
                else _derive_rpr(cloned_rPr, bold=True if rt["bold"] else None, italic=True if rt["italic"] else None)
            )
            _append_coalesced_run(container, rt["text"], rpr, deleted=False)

    if track_changes:
        new_p.append(container)
    return new_p


def _patch_docx_table_in_place(
    tbl_obj: Any,
    orig_rows: list[list[str]],
    rev_tbl_md: str,
    track_changes: bool,
    author: str,
    ts: str,
    rev_id_box: list[int],
) -> bool:
    """Update ONLY edited cells inside an existing Word `<w:tbl>`, preserving column widths, borders, merges, shading & fonts."""
    new_rows = _parse_md_table_rows(rev_tbl_md)
    if not new_rows:
        return False
    changed = False
    tbl_el = tbl_obj._tbl

    # If user added extra rows at bottom, clone last <w:tr> structure so borders & widths stay identical
    while len(tbl_obj.rows) < len(new_rows) and len(tbl_obj.rows) > 0:
        last_tr = tbl_el.findall(f"{{{_W_NS}}}tr")[-1]
        tbl_el.append(copy.deepcopy(last_tr))
        orig_rows = [*orig_rows, [""] * len(new_rows[0])]
        changed = True

    seen_tcs: set[Any] = set()
    for r_idx, row in enumerate(tbl_obj.rows):
        if r_idx >= len(new_rows):
            if track_changes:
                for cell in row.cells:
                    if cell._tc in seen_tcs:
                        continue
                    seen_tcs.add(cell._tc)
                    for cp in cell._tc.findall(f"{{{_W_NS}}}p"):
                        _mark_docx_paragraph_deleted(cp, author, ts, rev_id_box)
                        changed = True
            else:
                tbl_el.remove(row._tr)
                changed = True
            continue
        for c_idx, cell in enumerate(row.cells):
            if cell._tc in seen_tcs:
                continue
            seen_tcs.add(cell._tc)
            orig_val = (orig_rows[r_idx][c_idx].replace("\\|", "|") if r_idx < len(orig_rows) and c_idx < len(orig_rows[r_idx]) else "").strip()
            new_val = (new_rows[r_idx][c_idx] if c_idx < len(new_rows[r_idx]) else "").strip()
            if orig_val == new_val:
                continue
            ps = cell._tc.findall(f"{{{_W_NS}}}p")
            if not ps:
                continue
            _patch_docx_paragraph_in_place(ps[0], new_val, False, track_changes, author, ts, rev_id_box)
            for extra_p in ps[1:]:
                if track_changes:
                    _mark_docx_paragraph_deleted(extra_p, author, ts, rev_id_box)
                else:
                    cell._tc.remove(extra_p)
            changed = True
    return changed


def _classify_rev_block(blk: str) -> tuple[str, int]:
    s = (blk or "").strip()
    if _MD_IMG_ONLY_RE.match(s):
        return "image", 0
    if _is_md_table_block(s):
        return "table", 0
    m_h = re.match(r"^(#{1,4})\s+", s)
    if m_h:
        return "heading", max(1, len(m_h.group(1)) - 1)
    return "paragraph", 0


def _align_replace_blocks(
    orig_slice: list[dict[str, Any]],
    rev_slice: list[str],
) -> list[tuple[str, int | None, int | None]]:
    """Optimal monotone DP alignment inside a modified chunk (supports BOTH light edits AND full zh2en/en2zh translation!)."""
    m, n = len(orig_slice), len(rev_slice)
    if m == 0:
        return [("insert", None, j) for j in range(n)]
    if n == 0:
        return [("delete", i, None) for i in range(m)]

    rev_kinds = [_classify_rev_block(r) for r in rev_slice]

    def _pair_score(i: int, j: int) -> float:
        om = orig_slice[i]
        okind = om.get("kind", "paragraph")
        rkind, rlvl = rev_kinds[j]
        # Hard kind barriers: never map table<->prose or image<->prose
        if okind == "table" and rkind != "table":
            return -1e6
        if okind != "table" and rkind == "table":
            return -1e6
        if okind == "image" and rkind != "image":
            return -1e6
        if okind != "image" and rkind == "image":
            return -1e6
        if okind == "image" and rkind == "image":
            return 2.0 if om.get("text", "").strip() == rev_slice[j].strip() else 0.5
        a = re.sub(r"^#{1,6}\s+|\*+", "", om.get("text", "")).strip()[:500]
        b = re.sub(r"^#{1,6}\s+|\*+", "", rev_slice[j]).strip()[:500]
        sim = difflib.SequenceMatcher(None, a, b, autojunk=False).ratio() if (a and b) else 0.0
        # Positive base bonus for compatible kinds ensures 1-to-1 in-place patching even on full zh<->en translation!
        base = 0.45 if okind == rkind else 0.15
        if okind == "heading" and rkind == "heading" and om.get("level") == rlvl:
            base += 0.2
        return base + sim

    dp = [[0.0] * (n + 1) for _ in range(m + 1)]
    bt: list[list[str]] = [[""] * (n + 1) for _ in range(m + 1)]
    for i in range(1, m + 1):
        bt[i][0] = "D"
    for j in range(1, n + 1):
        bt[0][j] = "I"

    for i in range(1, m + 1):
        for j in range(1, n + 1):
            sc_match = dp[i - 1][j - 1] + _pair_score(i - 1, j - 1)
            sc_del = dp[i - 1][j]
            sc_ins = dp[i][j - 1]
            best = sc_match
            act = "M"
            if sc_del > best:
                best = sc_del
                act = "D"
            if sc_ins > best:
                best = sc_ins
                act = "I"
            dp[i][j] = best
            bt[i][j] = act

    ops: list[tuple[str, int | None, int | None]] = []
    i, j = m, n
    while i > 0 or j > 0:
        act = bt[i][j]
        if act == "M":
            ops.append(("match", i - 1, j - 1))
            i -= 1
            j -= 1
        elif act == "D":
            ops.append(("delete", i - 1, None))
            i -= 1
        else:
            ops.append(("insert", None, j - 1))
            j -= 1
    ops.reverse()
    return ops


def _max_existing_revision_id(doc_el: etree._Element) -> int:
    max_id = 0
    for el in doc_el.iter():
        vid = el.get(f"{{{_W_NS}}}id")
        if vid and vid.isdigit():
            max_id = max(max_id, int(vid))
    return max_id


def _patch_source_docx_bytes(
    doc_id: str,
    title: str,
    revised_text: str,
    track_changes: bool = True,
    author: str = "PaperHarness Co-Author",
) -> bytes | None:
    """Lossless in-place patcher over `source.docx` + `source_map.json`.
    Guarantees 100% preservation of original Word page setup, columns, headers, footers, styles,
    fonts, spacing, figures, tables, footnotes, citations, and untouched OMML equations.
    """
    safe_id = re.sub(r"[^A-Za-z0-9_-]", "", doc_id or "")
    if not safe_id:
        return None
    asset_dir = DOC_ASSETS_DIR / safe_id
    src_path = asset_dir / "source.docx"
    map_path = asset_dir / "source_map.json"
    if not src_path.exists() or not map_path.exists():
        return None

    source_map = json.loads(map_path.read_text(encoding="utf-8"))
    blocks_meta: list[dict[str, Any]] = list(source_map.get("blocks") or [])
    orig_title = str(source_map.get("orig_title") or "")
    title_body_idx = source_map.get("title_body_idx")
    orig_content = str(source_map.get("orig_content") or "\n\n".join(b.get("text", "") for b in blocks_meta))

    rev_norm = (revised_text or "").replace("\r\n", "\n").strip()
    orig_norm = orig_content.replace("\r\n", "\n").strip()
    title_unchanged = title_body_idx is None or (title or "").strip() == orig_title.strip()

    # Fast path: ZERO edits -> return the untouched original source.docx byte-for-byte!
    if rev_norm == orig_norm and title_unchanged:
        return src_path.read_bytes()

    doc = Document(str(src_path))
    body = doc.element.body
    orig_body_children = list(body)
    table_by_el = {t._tbl: t for t in doc.tables}
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    rev_id_box = [_max_existing_revision_id(doc.element) + 1]
    any_revision = False

    # Pre-collect nearest template paragraphs for insertions (body + headings by level)
    default_body_p: etree._Element | None = None
    heading_tpl_by_lvl: dict[int, etree._Element] = {}
    for bm in blocks_meta:
        bidx = bm.get("body_idx")
        if bidx is None or not (0 <= bidx < len(orig_body_children)):
            continue
        el = orig_body_children[bidx]
        if _local_tag(el) != "p":
            continue
        if bm.get("kind") == "paragraph" and default_body_p is None:
            default_body_p = el
        elif bm.get("kind") == "heading":
            heading_tpl_by_lvl.setdefault(int(bm.get("level") or 1), el)

    # 1. Patch title paragraph in-place ONLY if title actually changed
    if title_body_idx is not None and 0 <= title_body_idx < len(orig_body_children) and not title_unchanged:
        t_el = orig_body_children[title_body_idx]
        if _local_tag(t_el) == "p" and (title or "").strip():
            if _patch_docx_paragraph_in_place(t_el, title.strip(), True, track_changes, author, ts, rev_id_box):
                any_revision = True

    # 2. Align blocks against source_map["blocks"]
    orig_block_texts = [str(b.get("text") or "") for b in blocks_meta]
    rev_blocks = [b.strip() for b in re.split(r"\n[ \t]*\n+", rev_norm) if b.strip()] if rev_norm else []
    sm = difflib.SequenceMatcher(None, orig_block_texts, rev_blocks, autojunk=False)

    last_anchor_el: etree._Element | None = (
        orig_body_children[title_body_idx]
        if (title_body_idx is not None and 0 <= title_body_idx < len(orig_body_children))
        else None
    )

    def _insert_after_anchor(new_el: etree._Element) -> None:
        nonlocal last_anchor_el
        if last_anchor_el is not None and last_anchor_el.getparent() is body:
            pos = list(body).index(last_anchor_el) + 1
            body.insert(pos, new_el)
        else:
            # Always insert BEFORE the document's final <w:sectPr>
            sect_pr = body.find(f"{{{_W_NS}}}sectPr")
            if sect_pr is not None:
                body.insert(list(body).index(sect_pr), new_el)
            else:
                body.append(new_el)
        last_anchor_el = new_el

    def _delete_orig_block(bm: dict[str, Any]) -> None:
        nonlocal any_revision
        bidx = bm.get("body_idx")
        if bidx is None or not (0 <= bidx < len(orig_body_children)):
            return
        # Never delete a body paragraph just because its companion image preview line was removed
        if bm.get("kind") == "image" and bm.get("shared_with_text"):
            return
        el = orig_body_children[bidx]
        if el.getparent() is not body:
            return
        if _local_tag(el) == "p":
            if track_changes:
                _mark_docx_paragraph_deleted(el, author, ts, rev_id_box)
                any_revision = True
            else:
                # CRITICAL: never drop a paragraph carrying an inline section break (<w:pPr><w:sectPr>)
                pPr = el.find(f"{{{_W_NS}}}pPr")
                if pPr is not None and pPr.find(f"{{{_W_NS}}}sectPr") is not None:
                    for ch in list(el):
                        if _local_tag(ch) != "pPr":
                            el.remove(ch)
                else:
                    body.remove(el)
        elif _local_tag(el) == "tbl":
            tbl_obj = table_by_el.get(el)
            if track_changes and tbl_obj is not None:
                seen_tcs: set[Any] = set()
                for row in tbl_obj.rows:
                    for cell in row.cells:
                        if cell._tc in seen_tcs:
                            continue
                        seen_tcs.add(cell._tc)
                        for cp in cell._tc.findall(f"{{{_W_NS}}}p"):
                            _mark_docx_paragraph_deleted(cp, author, ts, rev_id_box)
                any_revision = True
            else:
                body.remove(el)

    def _insert_new_block(rev_txt: str) -> None:
        nonlocal any_revision
        rkind, rlvl = _classify_rev_block(rev_txt)
        if rkind == "image":
            m_img = _MD_IMG_ONLY_RE.match(rev_txt.strip())
            if m_img and "/api/doc-assets/" in m_img.group(1):
                # Do not emit raw markdown image text into Word; try embedding actual image if valid
                m_loc = re.match(r"^/api/doc-assets/([^/]+)/(.+)$", m_img.group(1))
                if m_loc:
                    try:
                        img_path = resolve_doc_asset_path(m_loc.group(1), m_loc.group(2))
                        tmp_p = doc.add_paragraph()
                        tmp_p.add_run().add_picture(str(img_path), width=Inches(5.2))
                        img_p_el = tmp_p._p
                        body.remove(img_p_el)
                        _insert_after_anchor(img_p_el)
                        any_revision = True
                    except Exception:
                        pass
            return
        if rkind == "table":
            rows = _parse_md_table_rows(rev_txt)
            if rows and rows[0]:
                ncols = max(len(r) for r in rows)
                tbl = doc.add_table(rows=len(rows), cols=ncols)
                for ri, rvals in enumerate(rows):
                    for ci, val in enumerate(rvals):
                        if ci < ncols:
                            tbl.cell(ri, ci).text = val
                tbl_el = tbl._tbl
                body.remove(tbl_el)
                _insert_after_anchor(tbl_el)
                any_revision = True
            return
        tpl_p = (
            heading_tpl_by_lvl.get(rlvl) or next(iter(heading_tpl_by_lvl.values()), default_body_p)
            if rkind == "heading"
            else (last_anchor_el if (last_anchor_el is not None and _local_tag(last_anchor_el) == "p") else default_body_p)
        )
        new_p = _create_cloned_paragraph_from_template(
            tpl_p, rev_txt, is_heading=(rkind == "heading"), track_changes=track_changes, author=author, ts=ts, rev_id_box=rev_id_box
        )
        _insert_after_anchor(new_p)
        any_revision = True

    def _patch_matched_block(bm: dict[str, Any], rev_txt: str) -> None:
        nonlocal any_revision, last_anchor_el
        bidx = bm.get("body_idx")
        if bidx is None or not (0 <= bidx < len(orig_body_children)):
            return
        el = orig_body_children[bidx]
        last_anchor_el = el
        if bm.get("text", "").strip() == rev_txt.strip():
            return  # 100% untouched!
        kind = bm.get("kind", "paragraph")
        if kind == "image":
            return  # Keep original drawing untouched
        if kind == "table" and _local_tag(el) == "tbl":
            tbl_obj = table_by_el.get(el)
            if tbl_obj is not None:
                if _patch_docx_table_in_place(tbl_obj, bm.get("rows") or [], rev_txt, track_changes, author, ts, rev_id_box):
                    any_revision = True
            return
        if _local_tag(el) == "p":
            if _patch_docx_paragraph_in_place(el, rev_txt, is_heading=(kind == "heading"), track_changes=track_changes, author=author, ts=ts, rev_id_box=rev_id_box):
                any_revision = True

    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            for oi in range(i1, i2):
                bidx = blocks_meta[oi].get("body_idx")
                if bidx is not None and 0 <= bidx < len(orig_body_children):
                    last_anchor_el = orig_body_children[bidx]
        elif tag == "delete":
            for oi in range(i1, i2):
                _delete_orig_block(blocks_meta[oi])
        elif tag == "insert":
            for rj in range(j1, j2):
                _insert_new_block(rev_blocks[rj])
        elif tag == "replace":
            orig_slice = blocks_meta[i1:i2]
            rev_slice = rev_blocks[j1:j2]
            for sub_op, si, sj in _align_replace_blocks(orig_slice, rev_slice):
                if sub_op == "match" and si is not None and sj is not None:
                    _patch_matched_block(orig_slice[si], rev_slice[sj])
                elif sub_op == "delete" and si is not None:
                    _delete_orig_block(orig_slice[si])
                elif sub_op == "insert" and sj is not None:
                    _insert_new_block(rev_slice[sj])

    if track_changes and any_revision:
        settings_el = doc.settings.element
        if settings_el.find(qn("w:trackRevisions")) is None:
            settings_el.append(OxmlElement("w:trackRevisions"))

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def _append_rich_tokens_to_fresh_para(
    p_el: etree._Element,
    tokens: list[dict[str, Any]],
    font_name: str = "Times New Roman",
    font_pt: float = 11.0,
) -> None:
    from backend.services.latex_to_omml import latex_to_docx_omml

    half_pt = int(round(font_pt * 2))
    for tk in tokens:
        if tk["kind"] == "math":
            p_el.append(latex_to_docx_omml(tk["latex"], display=tk["display"], font_pt=font_pt))
        elif tk["kind"] == "script":
            p_el.append(_make_run_xml(tk["text"], font_name=font_name, font_size_half_pt=half_pt, va=tk["va"]))
        else:
            p_el.append(_make_run_xml(tk["text"], font_name=font_name, font_size_half_pt=half_pt, bold=tk.get("bold", False), italic=tk.get("italic", False)))


def _add_fresh_docx_table(doc: Any, rows: list[list[str]]) -> None:
    if not rows or not rows[0]:
        return
    ncols = max(len(r) for r in rows)
    tbl = doc.add_table(rows=len(rows), cols=ncols)
    # Apply clean academic three-line borders (top/mid/bottom)
    tblPr = tbl._tbl.tblPr
    borders = etree.Element(f"{{{_W_NS}}}tblBorders")
    for side, val, sz in (("top", "single", "12"), ("bottom", "single", "12"), ("insideH", "none", "0"), ("insideV", "none", "0"), ("left", "none", "0"), ("right", "none", "0")):
        b = etree.SubElement(borders, f"{{{_W_NS}}}{side}")
        b.set(f"{{{_W_NS}}}val", val)
        if sz != "0":
            b.set(f"{{{_W_NS}}}sz", sz)
            b.set(f"{{{_W_NS}}}color", "16191F")
    tblPr.append(borders)
    for ri, rvals in enumerate(rows):
        for ci in range(ncols):
            val = rvals[ci] if ci < len(rvals) else ""
            cell = tbl.cell(ri, ci)
            if ri == 0:
                tcPr = cell._tc.get_or_add_tcPr()
                tcB = etree.SubElement(tcPr, f"{{{_W_NS}}}tcBorders")
                bb = etree.SubElement(tcB, f"{{{_W_NS}}}bottom")
                bb.set(f"{{{_W_NS}}}val", "single")
                bb.set(f"{{{_W_NS}}}sz", "6")
                bb.set(f"{{{_W_NS}}}color", "16191F")
            p = cell.paragraphs[0]
            p.paragraph_format.space_before = Pt(2)
            p.paragraph_format.space_after = Pt(2)
            _append_rich_tokens_to_fresh_para(
                p._p,
                _parse_markdown_to_docx_tokens(val, is_heading=False),
                font_pt=10.0,
            )
            if ri == 0:
                for run in p.runs:
                    run.bold = True


# ---------- Cross-Format Conversion Helpers (LaTeX <-> Word / Markdown) ----------
_LATEX_TOP_ENV_RE = re.compile(
    r"\\begin\{(abstract|table\*?|tabular\*?|figure\*?|itemize|enumerate|equation\*?|align\*?|gather\*?|multline\*?)\}"
    r"([\s\S]*?)"
    r"\\end\{\1\}",
    re.S,
)


def _strip_latex_comments_safe(text: str) -> str:
    """Remove unescaped LaTeX `% ...` line comments while preserving `\\%`."""
    out_lines: list[str] = []
    for ln in (text or "").replace("\r\n", "\n").splitlines():
        if re.match(r"^\s*%", ln):
            continue
        i = 0
        cut = len(ln)
        while i < len(ln):
            if ln[i] == "%":
                bs = 0
                j = i - 1
                while j >= 0 and ln[j] == "\\":
                    bs += 1
                    j -= 1
                if bs % 2 == 0:
                    cut = i
                    break
            i += 1
        out_lines.append(ln[:cut].rstrip())
    return "\n".join(out_lines)


def _extract_balanced_brace(text: str, open_idx: int) -> tuple[str, int] | None:
    """Given `text[open_idx] == '{'`, return `(inner_text, end_idx_exclusive)` handling nested `{}` & `\\{`/`\\}`."""
    if open_idx < 0 or open_idx >= len(text) or text[open_idx] != "{":
        return None
    depth = 0
    i = open_idx
    while i < len(text):
        ch = text[i]
        if ch == "\\":
            i += 2
            continue
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return text[open_idx + 1 : i], i + 1
        i += 1
    return None


def _replace_latex_1arg_cmd(text: str, cmds: tuple[str, ...], wrap_fn) -> str:
    """Replace 1-argument LaTeX macros (supporting nested braces) with `wrap_fn(inner)`."""
    pat = re.compile(r"\\(?:" + "|".join(re.escape(c) for c in cmds) + r")\s*\{")
    for _ in range(4):
        m = pat.search(text)
        if not m:
            break
        parts: list[str] = []
        pos = 0
        changed = False
        while True:
            m = pat.search(text, pos)
            if not m:
                parts.append(text[pos:])
                break
            open_idx = m.end() - 1
            parsed = _extract_balanced_brace(text, open_idx)
            if parsed is None:
                parts.append(text[pos : m.end()])
                pos = m.end()
                continue
            inner, end_idx = parsed
            parts.append(text[pos : m.start()])
            parts.append(str(wrap_fn(inner)))
            pos = end_idx
            changed = True
        text = "".join(parts)
        if not changed:
            break
    return text


def _latex_inline_to_md(text: str) -> str:
    """Convert inline LaTeX prose macros into clean Markdown/text for Word export while leaving math spans 100% intact."""
    if not text:
        return ""
    # 1. Protect math spans so `$ ... $`, `$$ ... $$`, `\[ ... \]`, `\begin{equation}...\end{equation}` stay pristine for OMML
    protected: list[str] = []

    def _stash_math(m: re.Match[str]) -> str:
        idx = len(protected)
        protected.append(m.group(0))
        return f"\uE030M{idx}\uE031"

    s = _MATH_TOKEN_RE.sub(_stash_math, text)

    # 2. Convert 2-arg \href{url}{label} -> label
    href_pat = re.compile(r"\\href\s*\{")
    pos = 0
    out_parts: list[str] = []
    while True:
        m = href_pat.search(s, pos)
        if not m:
            out_parts.append(s[pos:])
            break
        p1 = _extract_balanced_brace(s, m.end() - 1)
        if not p1:
            out_parts.append(s[pos : m.end()])
            pos = m.end()
            continue
        url_txt, after1 = p1
        ws_end = after1
        while ws_end < len(s) and s[ws_end] in " \t\n":
            ws_end += 1
        p2 = _extract_balanced_brace(s, ws_end) if ws_end < len(s) and s[ws_end] == "{" else None
        if not p2:
            out_parts.append(s[pos:after1])
            pos = after1
            continue
        lbl_txt, after2 = p2
        out_parts.append(s[pos : m.start()])
        out_parts.append(lbl_txt.strip() or url_txt.strip())
        pos = after2
    s = "".join(out_parts)

    # 3. Strip pure layout / non-printing macros
    s = _replace_latex_1arg_cmd(s, ("label", "vspace", "vspace*", "hspace", "hspace*", "bibliographystyle", "bibliography"), lambda _: "")
    s = re.sub(
        r"\\(?:centering|noindent|smallskip|medskip|bigskip|hfill|newpage|clearpage|maketitle|tableofcontents|"
        r"small|footnotesize|scriptsize|normalsize|large|Large|LARGE|huge|Huge|protect)\b",
        "",
        s,
    )

    # 4. Inline formatting macros -> Markdown spans parsed into real Word bold/italic runs
    s = _replace_latex_1arg_cmd(s, ("textbf", "mathbf", "bf"), lambda inner: f"**{inner.strip()}**" if inner.strip() else "")
    s = _replace_latex_1arg_cmd(s, ("textit", "emph", "underline"), lambda inner: f"*{inner.strip()}*" if inner.strip() else "")
    s = _replace_latex_1arg_cmd(s, ("texttt", "textsc", "text", "textrm", "textsf", "url"), lambda inner: inner.strip())
    s = _replace_latex_1arg_cmd(s, ("footnote",), lambda inner: f" ({inner.strip()})" if inner.strip() else "")

    # 5. Citations & cross-references -> clean readable brackets
    s = _replace_latex_1arg_cmd(
        s,
        ("cite", "citep", "citet", "citeauthor", "citeyear", "parencite", "textcite"),
        lambda inner: "[" + ", ".join(k.strip() for k in inner.split(",") if k.strip()) + "]",
    )
    s = _replace_latex_1arg_cmd(s, ("eqref",), lambda inner: f"({inner.strip()})")
    s = _replace_latex_1arg_cmd(s, ("ref", "autoref", "cref", "Cref", "nameref"), lambda inner: f"[{inner.strip()}]")

    # 6. Punctuation & TeX escapes
    s = s.replace("``", "“").replace("''", "”").replace("---", "—").replace("--", "–")
    s = s.replace("~", " ")
    s = re.sub(r"\\([%&_#$])", r"\1", s)
    s = re.sub(r"[ \t]{2,}", " ", s)

    # 7. Restore stashed math verbatim
    for idx, orig_m in enumerate(protected):
        s = s.replace(f"\uE030M{idx}\uE031", orig_m)
    return s.strip()


def _parse_latex_tabular_rows(tabular_body: str) -> list[list[str]]:
    """Parse a LaTeX `tabular` environment body into 2D cell strings for native Word three-line table generation."""
    body = tabular_body.strip()
    # Skip column specification `{lccc}` (or optional width arg for tabular* `{width}{cols}`)
    for _ in range(2):
        if body.startswith("{"):
            parsed = _extract_balanced_brace(body, 0)
            if parsed:
                body = body[parsed[1] :].lstrip()
                if not body.startswith("{"):
                    break
        else:
            break
    # Remove rule / spacing commands
    body = re.sub(r"\\(?:toprule|midrule|bottomrule|hline|addlinespace)\b(?:\[[^\]]*\])?", "", body)
    body = re.sub(r"\\cmidrule(?:\([^)]*\))?\{[^}]*\}", "", body)
    body = re.sub(r"\\cline\{[^}]*\}", "", body)
    body = re.sub(r"\\rowcolor(?:\[[^\]]*\])?\{[^}]*\}", "", body)

    # Expand \multicolumn{n}{align}{content} -> content
    mc_pat = re.compile(r"\\multicolumn\s*\{")
    pos = 0
    mc_out: list[str] = []
    while True:
        m = mc_pat.search(body, pos)
        if not m:
            mc_out.append(body[pos:])
            break
        p1 = _extract_balanced_brace(body, m.end() - 1)
        if not p1:
            mc_out.append(body[pos : m.end()])
            pos = m.end()
            continue
        i2 = p1[1]
        while i2 < len(body) and body[i2] in " \t\n":
            i2 += 1
        p2 = _extract_balanced_brace(body, i2) if i2 < len(body) and body[i2] == "{" else None
        if not p2:
            mc_out.append(body[pos : p1[1]])
            pos = p1[1]
            continue
        i3 = p2[1]
        while i3 < len(body) and body[i3] in " \t\n":
            i3 += 1
        p3 = _extract_balanced_brace(body, i3) if i3 < len(body) and body[i3] == "{" else None
        if not p3:
            mc_out.append(body[pos : p2[1]])
            pos = p2[1]
            continue
        mc_out.append(body[pos : m.start()])
        mc_out.append(p3[0])
        pos = p3[1]
    body = "".join(mc_out)

    # Split rows by `\\` (with optional `[2pt]` spacing)
    raw_rows = re.split(r"\\\\(?:\s*\[[^\]]*\])?", body)
    rows: list[list[str]] = []
    for rr in raw_rows:
        rr_clean = rr.strip()
        if not rr_clean:
            continue
        cells = [_latex_inline_to_md(c.strip()) for c in re.split(r"(?<!\\)&", rr_clean)]
        if any(c for c in cells):
            rows.append(cells)
    return rows


def _extract_caption_from_env(env_body: str) -> str:
    m = re.search(r"\\caption(?:\[[^\]]*\])?\s*\{", env_body)
    if not m:
        return ""
    parsed = _extract_balanced_brace(env_body, m.end() - 1)
    if not parsed:
        return ""
    return _latex_inline_to_md(parsed[0])


def _extract_latex_blocks(txt: str) -> list[tuple[str, str]]:
    """Parse LaTeX body into structured blocks for high-fidelity Word (.docx) conversion."""
    cleaned = _strip_latex_comments_safe(txt)
    blocks: list[tuple[str, str]] = []

    def _emit_prose_chunk(chunk: str) -> None:
        for raw in re.split(r"\n[ \t]*\n+", chunk.strip()):
            b = raw.strip()
            if not b:
                continue
            if _MD_IMG_ONLY_RE.match(b):
                blocks.append(("img", b))
                continue
            if _is_md_table_block(b):
                blocks.append(("tbl", b))
                continue
            m_tex = re.match(r"^\\(section|subsection|subsubsection|paragraph)\*?\s*\{", b)
            if m_tex:
                parsed = _extract_balanced_brace(b, m_tex.end() - 1)
                if parsed:
                    htxt, end_i = parsed
                    lvl_map = {"section": "h1", "subsection": "h2", "subsubsection": "h3", "paragraph": "h3"}
                    blocks.append((lvl_map[m_tex.group(1)], _latex_inline_to_md(htxt)))
                    rest = b[end_i:].strip()
                    if rest:
                        _emit_prose_chunk(rest)
                    continue
            m_md = re.match(r"^(#{1,4})\s+(.+?)(?:\n([\s\S]*))?$", b)
            if m_md:
                lvl = f"h{min(3, max(1, len(m_md.group(1)) - 1)) if len(m_md.group(1)) >= 2 else 1}"
                blocks.append((lvl, _latex_inline_to_md(m_md.group(2).strip())))
                if m_md.group(3) and m_md.group(3).strip():
                    _emit_prose_chunk(m_md.group(3).strip())
                continue
            conv = _latex_inline_to_md(b)
            if conv:
                blocks.append(("p", conv))

    pos = 0
    for m in _LATEX_TOP_ENV_RE.finditer(cleaned):
        if m.start() > pos:
            _emit_prose_chunk(cleaned[pos : m.start()])
        env = m.group(1)
        body = m.group(2)
        env_base = env.rstrip("*")
        if env_base == "abstract":
            blocks.append(("h1", "Abstract"))
            for para in re.split(r"\n[ \t]*\n+", body.strip()):
                conv = _latex_inline_to_md(para.strip())
                if conv:
                    blocks.append(("p", conv))
        elif env_base in ("table", "tabular"):
            cap = _extract_caption_from_env(body)
            if cap:
                blocks.append(("caption", cap))
            if env_base == "table":
                m_tab = re.search(r"\\begin\{tabular\*?\}([\s\S]*?)\\end\{tabular\*?\}", body)
                tab_body = m_tab.group(1) if m_tab else ""
            else:
                tab_body = body
            rows = _parse_latex_tabular_rows(tab_body) if tab_body else []
            if rows:
                blocks.append(("tex_tbl", json.dumps(rows, ensure_ascii=False)))
        elif env_base == "figure":
            refs = re.findall(r"\\includegraphics(?:\[[^\]]*\])?\{([^}]+)\}", body)
            for ref in refs:
                blocks.append(("tex_img", ref.strip()))
            cap = _extract_caption_from_env(body)
            if cap:
                blocks.append(("caption", cap))
        elif env_base in ("itemize", "enumerate"):
            kind = "li_bullet" if env_base == "itemize" else "li_num"
            items = re.split(r"\\item(?:\[[^\]]*\])?\s*", body)
            for it in items[1:]:
                conv = _latex_inline_to_md(it.strip())
                if conv:
                    blocks.append((kind, conv))
        else:
            # Display math environments (equation/align/gather/multline) -> preserved verbatim for native Word OMML
            blocks.append(("p", m.group(0).strip()))
        pos = m.end()

    if pos < len(cleaned):
        _emit_prose_chunk(cleaned[pos:])
    return blocks


def _build_fresh_docx_bytes(
    title: str,
    revised_text: str,
    original_text: str | None = None,
    track_changes: bool = True,
    author: str = "PaperHarness Co-Author",
    source_type: str = "",
    workspace_root: str | None = None,
) -> bytes:
    """Fallback clean publication Word (.docx) builder when exporting non-.docx sources (e.g. .md/.tex/.pdf).
    Supports structured LaTeX conversion (abstract, booktabs tabular -> Word three-line table,
    workspace \\includegraphics embedding including rasterized PDF/SVG figures, itemize/enumerate,
    inline \\textbf/\\textit/\\emph, and native Word OMML equations).
    """
    from backend.services.latex_to_omml import latex_to_docx_omml

    doc = Document()
    for section in doc.sections:
        section.top_margin = Inches(1.0)
        section.bottom_margin = Inches(1.0)
        section.left_margin = Inches(1.0)
        section.right_margin = Inches(1.0)

    normal = doc.styles["Normal"]
    normal.font.name = "Times New Roman"
    normal.font.size = Pt(11)
    normal._element.rPr.rFonts.set(qn("w:eastAsia"), "SimSun")

    if track_changes and original_text is not None:
        settings_el = doc.settings.element
        if settings_el.find(qn("w:trackRevisions")) is None:
            settings_el.append(OxmlElement("w:trackRevisions"))

    tp = doc.add_paragraph()
    tp.paragraph_format.space_after = Pt(14)
    trun = tp.add_run(title or "Untitled Manuscript")
    trun.bold = True
    trun.font.size = Pt(16)
    trun.font.name = "Times New Roman"
    trun.font.color.rgb = RGBColor(0x16, 0x19, 0x1F)

    ts = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    rev_id = [1]

    def _next_rev() -> int:
        v = rev_id[0]
        rev_id[0] += 1
        return v

    is_latex_source = source_type in ("latex", "tex", "latex_dir") or bool(
        re.search(
            r"\\(?:section|subsection|begin\{(?:abstract|itemize|enumerate|tabular|table|figure|equation|align)\}|textbf|textit|emph|cite)\b",
            revised_text or "",
        )
    )

    def parse_blocks(txt: str) -> list[tuple[str, str]]:
        if is_latex_source:
            return _extract_latex_blocks(txt)
        blocks: list[tuple[str, str]] = []
        for raw in re.split(r"\n[ \t]*\n+", (txt or "").replace("\r\n", "\n").strip()):
            b = raw.strip()
            if not b:
                continue
            if _MD_IMG_ONLY_RE.match(b):
                blocks.append(("img", b))
                continue
            if _is_md_table_block(b):
                blocks.append(("tbl", b))
                continue
            m_md = re.match(r"^(#{1,4})\s+(.+?)(?:\n([\s\S]*))?$", b)
            if m_md:
                lvl = f"h{min(3, max(1, len(m_md.group(1)) - 1)) if len(m_md.group(1)) >= 2 else 1}"
                blocks.append((lvl, m_md.group(2).strip()))
                if m_md.group(3) and m_md.group(3).strip():
                    blocks.append(("p", m_md.group(3).strip()))
                continue
            lines = [ln.strip() for ln in b.splitlines() if ln.strip()]
            if len(lines) >= 1 and all(re.match(r"^[-*•]\s+", ln) for ln in lines):
                for ln in lines:
                    blocks.append(("li_bullet", re.sub(r"^[-*•]\s+", "", ln)))
                continue
            if len(lines) >= 1 and all(re.match(r"^\d+[.)]\s+", ln) for ln in lines):
                for ln in lines:
                    blocks.append(("li_num", re.sub(r"^\d+[.)]\s+", "", ln)))
                continue
            blocks.append(("p", b))
        return blocks

    def _embed_tex_workspace_figure(ref: str) -> bool:
        try:
            from backend.services.tex_workspace import read_workspace_asset_preview

            raw_bytes, media_type = read_workspace_asset_preview(ref, root_dir=workspace_root)
            if media_type == "image/svg+xml":
                svg_doc = pymupdf.open(stream=raw_bytes, filetype="svg")
                raw_bytes = svg_doc[0].get_pixmap(matrix=pymupdf.Matrix(2.2, 2.2), alpha=False).tobytes("png")
                svg_doc.close()
            p_img = doc.add_paragraph()
            p_img.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p_img.paragraph_format.space_before = Pt(6)
            p_img.paragraph_format.space_after = Pt(2)
            p_img.add_run().add_picture(io.BytesIO(raw_bytes), width=Inches(5.4))
            return True
        except Exception:
            return False

    def _emit_single_block(kind: str, txt: str, orig_txt: str | None = None, wrap_all: str | None = None) -> None:
        if kind == "img":
            m_img = _MD_IMG_ONLY_RE.match(txt)
            if m_img:
                m_loc = re.match(r"^/api/doc-assets/([^/]+)/(.+)$", m_img.group(1))
                if m_loc:
                    try:
                        img_p = resolve_doc_asset_path(m_loc.group(1), m_loc.group(2))
                        p_img = doc.add_paragraph()
                        p_img.alignment = WD_ALIGN_PARAGRAPH.CENTER
                        p_img.add_run().add_picture(str(img_p), width=Inches(5.4))
                        return
                    except Exception:
                        pass
            return
        if kind == "tex_img":
            if not _embed_tex_workspace_figure(txt):
                p_ph = doc.add_paragraph()
                p_ph.alignment = WD_ALIGN_PARAGRAPH.CENTER
                r_ph = p_ph.add_run(f"[Figure: {txt}]")
                r_ph.italic = True
                r_ph.font.size = Pt(10)
                r_ph.font.color.rgb = RGBColor(0x66, 0x6E, 0x7A)
            return
        if kind == "caption":
            p_cap = doc.add_paragraph()
            p_cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p_cap.paragraph_format.space_before = Pt(2)
            p_cap.paragraph_format.space_after = Pt(8)
            _append_rich_tokens_to_fresh_para(p_cap._p, _parse_markdown_to_docx_tokens(txt), font_pt=10.0)
            return
        if kind == "tbl":
            _add_fresh_docx_table(doc, _parse_md_table_rows(txt))
            return
        if kind == "tex_tbl":
            try:
                rows = json.loads(txt)
                if isinstance(rows, list) and rows:
                    _add_fresh_docx_table(doc, rows)
            except Exception:
                pass
            return
        if kind.startswith("h"):
            lvl = int(kind[1])
            h = doc.add_heading("", level=lvl)
            run = h.add_run(txt)
            run.font.name = "Times New Roman"
            run.font.color.rgb = RGBColor(0x1E, 0x3A, 0x5F)
            return
        if kind in ("li_bullet", "li_num"):
            p = doc.add_paragraph(style="List Bullet" if kind == "li_bullet" else "List Number")
            p.paragraph_format.line_spacing = 1.25
            p.paragraph_format.space_after = Pt(3)
            _append_rich_tokens_to_fresh_para(p._p, _parse_markdown_to_docx_tokens(txt), font_pt=11.0)
            return
        p = doc.add_paragraph()
        p.paragraph_format.line_spacing = 1.35
        p.paragraph_format.space_after = Pt(6)
        if wrap_all == "del":
            d_el = _make_rev_wrapper("del", _next_rev(), author, ts)
            d_el.append(_build_run_from_rpr(txt, None, deleted=True))
            p._p.append(d_el)
            return
        if wrap_all == "ins":
            i_el = _make_rev_wrapper("ins", _next_rev(), author, ts)
            _append_rich_tokens_to_fresh_para(i_el, _parse_markdown_to_docx_tokens(txt), font_pt=11.0)
            p._p.append(i_el)
            return
        if orig_txt is None or orig_txt == txt:
            _append_rich_tokens_to_fresh_para(p._p, _parse_markdown_to_docx_tokens(txt), font_pt=11.0)
            return
        o_toks = _parse_markdown_to_docx_tokens(orig_txt)
        r_toks = _parse_markdown_to_docx_tokens(txt)
        sm_t = difflib.SequenceMatcher(None, [t["key"] for t in o_toks], [t["key"] for t in r_toks], autojunk=False)
        for tag, i1, i2, j1, j2 in sm_t.get_opcodes():
            if tag == "equal":
                _append_rich_tokens_to_fresh_para(p._p, r_toks[j1:j2], font_pt=11.0)
            elif tag in ("delete", "replace"):
                d_el = _make_rev_wrapper("del", _next_rev(), author, ts)
                for ot in o_toks[i1:i2]:
                    if ot["kind"] == "math":
                        d_el.append(latex_to_docx_omml(ot["latex"], display=ot["display"], font_pt=11.0))
                    else:
                        _append_coalesced_run(d_el, ot["text"], None, deleted=True)
                p._p.append(d_el)
                if tag == "replace":
                    i_el = _make_rev_wrapper("ins", _next_rev(), author, ts)
                    _append_rich_tokens_to_fresh_para(i_el, r_toks[j1:j2], font_pt=11.0)
                    p._p.append(i_el)
            elif tag == "insert":
                i_el = _make_rev_wrapper("ins", _next_rev(), author, ts)
                _append_rich_tokens_to_fresh_para(i_el, r_toks[j1:j2], font_pt=11.0)
                p._p.append(i_el)

    rev_blocks = parse_blocks(revised_text)
    if track_changes and original_text is not None:
        orig_blocks = parse_blocks(original_text)
        sm_b = difflib.SequenceMatcher(None, [b[1] for b in orig_blocks], [b[1] for b in rev_blocks], autojunk=False)
        for tag, i1, i2, j1, j2 in sm_b.get_opcodes():
            if tag == "equal":
                for k in range(j1, j2):
                    _emit_single_block(rev_blocks[k][0], rev_blocks[k][1])
            elif tag == "delete":
                for k in range(i1, i2):
                    _emit_single_block(orig_blocks[k][0], orig_blocks[k][1], wrap_all="del")
            elif tag == "insert":
                for k in range(j1, j2):
                    _emit_single_block(rev_blocks[k][0], rev_blocks[k][1], wrap_all="ins")
            elif tag == "replace":
                paired = min(i2 - i1, j2 - j1)
                for off in range(paired):
                    ok, ot = orig_blocks[i1 + off]
                    rk, rt = rev_blocks[j1 + off]
                    _emit_single_block(rk, rt, orig_txt=ot if ok == rk == "p" else None)
                for k in range(i1 + paired, i2):
                    _emit_single_block(orig_blocks[k][0], orig_blocks[k][1], wrap_all="del")
                for k in range(j1 + paired, j2):
                    _emit_single_block(rev_blocks[k][0], rev_blocks[k][1], wrap_all="ins")
    else:
        for kind_r, txt_r in rev_blocks:
            _emit_single_block(kind_r, txt_r)

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def export_docx_bytes(
    title: str,
    revised_text: str,
    original_text: str | None = None,
    track_changes: bool = True,
    author: str = "PaperHarness Co-Author",
    doc_id: str | None = None,
    source_type: str = "",
    workspace_root: str | None = None,
) -> bytes:
    """Export Word (.docx). When `doc_id` (or embedded doc-assets ID) resolves to an imported `source.docx`,
    patches the original Word file IN-PLACE preserving 100% of fonts, margins, columns, headers, footers,
    styles, images, tables, fields, and untouched OMML equations; otherwise builds a clean academic .docx.
    """
    eff_doc_id = (doc_id or "").strip()
    if not eff_doc_id:
        m = _DOC_ASSET_ID_RE.search(revised_text or "") or _DOC_ASSET_ID_RE.search(original_text or "")
        if m:
            eff_doc_id = m.group(1)

    if eff_doc_id:
        patched = _patch_source_docx_bytes(
            doc_id=eff_doc_id,
            title=title,
            revised_text=revised_text,
            track_changes=track_changes,
            author=author,
        )
        if patched is not None:
            return patched

    return _build_fresh_docx_bytes(
        title=title,
        revised_text=revised_text,
        original_text=original_text,
        track_changes=track_changes,
        author=author,
        source_type=source_type,
        workspace_root=workspace_root,
    )


def _escape_latex_plain(text: str) -> str:
    """Safely convert Markdown inline spans (`**bold**`, `*italic*`, `` `code` ``, links) and escape
    LaTeX special characters (`%`, `&`, `#`, `_`, `~`, `^`) OUTSIDE math spans so generated `.tex` compiles cleanly.
    """
    if not text:
        return ""
    slots: list[str] = []

    def _stash(val: str) -> str:
        idx = len(slots)
        slots.append(val)
        return f"\uE040T{idx}\uE041"

    def _esc_raw(s: str) -> str:
        s = re.sub(r"(?<!\\)%", r"\\%", s)
        s = re.sub(r"(?<!\\)&", r"\\&", s)
        s = re.sub(r"(?<!\\)#", r"\\#", s)
        s = re.sub(r"(?<!\\)_", r"\\_", s)
        s = s.replace("~", r"\textasciitilde{}").replace("^", r"\textasciicircum{}")
        return s

    # 1. Stash math spans verbatim (never touch `$ ... $` / `$$ ... $$` / `\begin{equation}...`)
    s = _MATH_TOKEN_RE.sub(lambda m: _stash(m.group(0)), text)

    # 2. Stash inline code `` `...` ``
    s = re.sub(r"`([^`\n]+)`", lambda m: _stash(f"\\texttt{{{_esc_raw(m.group(1))}}}"), s)

    # 3. Stash Markdown links `[label](url)` -> `\href{url}{label}`
    s = re.sub(
        r"\[([^\]]+)\]\((https?://[^)\s]+)\)",
        lambda m: _stash(f"\\href{{{m.group(2)}}}{{{_esc_raw(m.group(1))}}}"),
        s,
    )

    # 4. Stash inline bold/italic spans (escaping their plain text safely)
    def _conv_md_span(m: re.Match[str]) -> str:
        if m.group(2) is not None:
            return _stash(f"\\textbf{{\\textit{{{_esc_raw(m.group(2))}}}}}")
        if m.group(3) is not None:
            return _stash(f"\\textbf{{{_esc_raw(m.group(3))}}}")
        return _stash(f"\\textit{{{_esc_raw(m.group(4) or '')}}}")

    s = _INLINE_MD_SPAN_RE.sub(_conv_md_span, s)

    # 5. Escape remaining plain prose special chars
    s = _esc_raw(s)

    # 6. Restore stashed LaTeX & math fragments
    for idx, val in enumerate(slots):
        s = s.replace(f"\uE040T{idx}\uE041", val)
    return s


def _md_table_to_latex(block: str) -> str:
    """Convert a Markdown pipe table into a clean publication-grade `booktabs` three-line LaTeX table."""
    rows = _parse_md_table_rows(block)
    if not rows or not rows[0]:
        return _escape_latex_plain(block)
    ncols = max(len(r) for r in rows)
    col_spec = "l" + ("c" * max(0, ncols - 1))
    lines = [
        "\\begin{table}[t]",
        "  \\centering",
        f"  \\begin{{tabular}}{{{col_spec}}}",
        "    \\toprule",
    ]
    for ri, rvals in enumerate(rows):
        padded = [rvals[ci] if ci < len(rvals) else "" for ci in range(ncols)]
        escaped = [_escape_latex_plain(c) for c in padded]
        if ri == 0:
            escaped = [f"\\textbf{{{c}}}" if c and not c.startswith("\\textbf{") else c for c in escaped]
        lines.append("    " + " & ".join(escaped) + " \\\\")
        if ri == 0 and len(rows) > 1:
            lines.append("    \\midrule")
    lines.extend([
        "    \\bottomrule",
        "  \\end{tabular}",
        "\\end{table}",
    ])
    return "\n".join(lines)


def _display_math_to_latex_env(inner: str) -> str:
    body = inner.strip()
    has_align_ops = ("\\\\" in body or "&" in body) and not re.search(
        r"\\begin\{(?:aligned|cases|bmatrix|pmatrix|vmatrix|array)\}", body
    )
    if has_align_ops:
        return f"\\begin{{align}}\n  {body}\n\\end{{align}}"
    return f"\\begin{{equation}}\n  {body}\n\\end{{equation}}"


def _markdown_to_latex_body(content: str) -> str:
    """Structured converter from Word/Markdown/PDF extracted text to clean, compilable LaTeX body."""
    raw_text = (content or "").replace("\r\n", "\n").strip()
    if not raw_text:
        return ""
    # If the source already uses LaTeX structure (e.g. Sample Paper), keep LaTeX commands intact!
    if re.search(r"\\(?:section|subsection|begin\{(?:equation|align|table|figure|abstract)\})\b", raw_text):
        return raw_text

    out_blocks: list[str] = []
    for raw in re.split(r"\n[ \t]*\n+", raw_text):
        b = raw.strip()
        if not b:
            continue

        # 1. Standalone display math `$$ ... $$` -> equation / align
        m_disp = re.fullmatch(r"\$\$([\s\S]+?)\$\$", b)
        if m_disp:
            out_blocks.append(_display_math_to_latex_env(m_disp.group(1)))
            continue

        # 2. Markdown image `![alt](url)` -> clean figure environment template
        m_img = re.fullmatch(r"!\[([^\]]*)\]\(([^)\s]+)\)", b)
        if m_img:
            alt = m_img.group(1).strip() or "Figure"
            fname = Path(m_img.group(2).split("?")[0]).name or "figure.png"
            out_blocks.append(
                "\\begin{figure}[t]\n"
                "  \\centering\n"
                f"  % TODO: 请确保图片文件 {fname} 位于 .tex 同目录或 figures/ 目录下\n"
                f"  \\includegraphics[width=0.95\\linewidth]{{{fname}}}\n"
                f"  \\caption{{{_escape_latex_plain(alt)}}}\n"
                "\\end{figure}"
            )
            continue

        # 3. Markdown table -> booktabs three-line table
        if _is_md_table_block(b):
            out_blocks.append(_md_table_to_latex(b))
            continue

        # 4. Markdown headings (`#`/`##`/`###`/`####`) + optional body lines
        m_hd = re.match(r"^(#{1,4})\s+(.+?)(?:\n([\s\S]*))?$", b)
        if m_hd:
            hashes = len(m_hd.group(1))
            htxt = re.sub(r"^\*\*(.+)\*\*$", r"\1", m_hd.group(2).strip())
            cmd = "\\section" if hashes <= 2 else ("\\subsection" if hashes == 3 else "\\subsubsection")
            out_blocks.append(f"{cmd}{{{_escape_latex_plain(htxt)}}}")
            rest = (m_hd.group(3) or "").strip()
            if rest:
                out_blocks.append(_markdown_to_latex_body(rest))
            continue

        # 5. Bullet / numbered lists -> itemize / enumerate
        lines = [ln.strip() for ln in b.splitlines() if ln.strip()]
        if lines and all(re.match(r"^[-*•]\s+", ln) for ln in lines):
            items = ["  \\item " + _escape_latex_plain(re.sub(r"^[-*•]\s+", "", ln)) for ln in lines]
            out_blocks.append("\\begin{itemize}\n" + "\n".join(items) + "\n\\end{itemize}")
            continue
        if lines and all(re.match(r"^\d+[.)]\s+", ln) for ln in lines):
            items = ["  \\item " + _escape_latex_plain(re.sub(r"^\d+[.)]\s+", "", ln)) for ln in lines]
            out_blocks.append("\\begin{enumerate}\n" + "\n".join(items) + "\n\\end{enumerate}")
            continue

        # 6. Normal prose paragraph (also promote inline `$$...$$` cleanly)
        if "$$" in b:
            parts: list[str] = []
            last = 0
            for mm in re.finditer(r"\$\$([\s\S]+?)\$\$", b):
                pre = b[last : mm.start()].strip()
                if pre:
                    parts.append(_escape_latex_plain(pre))
                parts.append(_display_math_to_latex_env(mm.group(1)))
                last = mm.end()
            tail = b[last:].strip()
            if tail:
                parts.append(_escape_latex_plain(tail))
            out_blocks.append("\n".join(parts))
        else:
            out_blocks.append(_escape_latex_plain(b))

    return "\n\n".join(out_blocks)


def export_latex_string(
    title: str,
    content: str,
    preamble: str = "",
    postamble: str = "",
    source_type: str = "",
) -> str:
    """Produce a lossless LaTeX document.
    - When `preamble` already contains `\\begin{document}` (as produced by `split_tex_document_lossless`),
      reassembles `preamble + content + postamble` verbatim with ZERO duplicate `\\begin{document}` or injected `\\maketitle`.
    - When `source_type == 'latex'` (e.g. an imported `.tex` subfile without `\\begin{document}`), returns `content` untouched.
    - When converting a non-LaTeX document (`.md`/`.docx`/`.pdf`), converts headings, bold/italic, Markdown tables
      (`booktabs`), lists (`itemize`/`enumerate`), display math (`equation`/`align`), and detects CJK (`xeCJK`).
    """
    if preamble and re.search(r"\\begin\{document\}", preamble):
        if postamble:
            return f"{preamble}{content}{postamble}"
        if re.search(r"\\end\{document\}", content):
            return f"{preamble}{content}"
        sep = "" if (not content or content.endswith("\n")) else "\n"
        return f"{preamble}{content}{sep}\\end{{document}}\n"

    if preamble.strip():
        # Legacy caller supplied a preamble without \begin{document}
        if postamble:
            return f"{preamble.rstrip()}\n\\begin{{document}}\n{content}{postamble}"
        return f"{preamble.rstrip()}\n\\begin{{document}}\n{content}\n\\end{{document}}\n"

    if source_type in ("latex", "tex", "latex_dir") or re.search(r"\\documentclass\b|\\begin\{document\}", content or ""):
        return content

    # Structured conversion when exporting from non-LaTeX source (.docx / .md / .pdf / sample)
    tex_body = _markdown_to_latex_body(content)
    has_cjk = bool(re.search(r"[\u4e00-\u9fff]", f"{title}\n{content}"))
    cjk_pkg = "% 含中文内容，请使用 XeLaTeX 编译\n\\usepackage{xeCJK}\n" if has_cjk else ""
    safe_title = _escape_latex_plain(title or "Untitled Manuscript")
    return (
        "\\documentclass[10pt,twocolumn,letterpaper]{article}\n"
        "\\usepackage{amsmath,amssymb,booktabs,graphicx,hyperref}\n"
        f"{cjk_pkg}"
        f"\\title{{{safe_title}}}\n"
        "\\author{PaperHarness Author}\n"
        "\\date{}\n\n"
        "\\begin{document}\n"
        "\\maketitle\n\n"
        f"{tex_body.strip()}\n\n"
        "\\end{document}\n"
    )


def export_latex_bytes(
    title: str,
    content: str,
    preamble: str = "",
    postamble: str = "",
    source_type: str = "",
    doc_id: str | None = None,
) -> bytes:
    """Losslessly reassemble `.tex` bytes restoring exact original line endings (`\\r\\n` vs `\\n`) and UTF-8 BOM."""
    newline = "\n"
    had_bom = False
    if doc_id:
        safe_id = re.sub(r"[^A-Za-z0-9_-]", "", doc_id)
        meta_path = DOC_ASSETS_DIR / safe_id / "source_meta.json"
        if meta_path.exists():
            try:
                meta = json.loads(meta_path.read_text(encoding="utf-8"))
                newline = "\r\n" if meta.get("newline") == "\r\n" else "\n"
                had_bom = bool(meta.get("had_bom", False))
            except Exception:
                pass
    tex = export_latex_string(title=title, content=content, preamble=preamble, postamble=postamble, source_type=source_type)
    tex_norm = tex.replace("\r\n", "\n")
    if newline == "\r\n":
        tex_norm = tex_norm.replace("\n", "\r\n")
    return tex_norm.encode("utf-8-sig" if had_bom else "utf-8")
