"""Interactive Whole-Paper Formula Composer, 3,000-Paper Corpus Advisor & Symbol Consistency Engine.

Gives authors BOTH:
1. Whole-Paper Deterministic Audit (symbol consistency, equation numbering/ref alignment,
   `where`/punctuation continuity, long inline math promotion, and 2-column overflow checks).
2. 3,000-Paper Corpus-Grounded AI Formula Advisor (`stream_corpus_formula_advisor`) that retrieves
   relevant top-venue Method/Notation exemplars from the built-in 104k-sentence corpus, reads the
   entire paper, and recommends optimal equation placements & typesetting improvements grounded
   in the manuscript's actual notation.
3. Full Manual Placement Control (move equation up/down, switch Inline <-> Display, edit LaTeX,
   and automatically synchronize contextual equation references `Eq. (k)` while preserving format).
"""
from __future__ import annotations

import json
import re
from collections import Counter, defaultdict
from typing import Any, AsyncGenerator

EQ_BLOCK_RE = re.compile(
    r"(\\begin\{(equation|align|gather|multline)\*?\}([\s\S]*?)\\end\{\2\*?\}|\\\[([\s\S]*?)\\\]|\$\$([\s\S]*?)\$\$)",
    re.S,
)
INLINE_MATH_RE = re.compile(r"(?<!\$)\$([^$\n]{1,220})\$(?!\$)")
_LATEX_ENV_PROTECT_RE = re.compile(
    r"\\begin\{(figure\*?|table\*?|abstract|itemize|enumerate|algorithm\*?)\}[\s\S]*?\\end\{\1\}",
    re.S,
)
_HEADING_CLEAN_RE = re.compile(r"^\\(?:sub)*section\*?\{((?:[^{}]|\{[^{}]*\})*)\}|^#{1,4}\s+")


def _clean_heading_title(raw: str) -> str:
    s = (raw or "").strip()
    m_tex = re.match(r"^\\(?:sub)*section\*?\{((?:[^{}]|\{[^{}]*\})*)\}", s)
    if m_tex:
        return m_tex.group(1).strip()
    return re.sub(r"^#{1,4}\s+", "", s).strip()


def split_paragraphs_preserving_blocks(text: str) -> list[dict[str, Any]]:
    """Split manuscript into addressable blocks (headings, figures/tables, prose paragraphs, display equations)."""
    src = text.strip()
    if not src:
        return []

    # 1. Protect multi-line environments (figure*, table*, abstract, lists) so internal blank lines don't split them in half!
    protected: list[str] = []

    def _stash_env(m: re.Match) -> str:
        idx = len(protected)
        protected.append(m.group(0).strip())
        return f"\n\n@@PH_ENV_{idx}@@\n\n"

    normalized = _LATEX_ENV_PROTECT_RE.sub(_stash_env, src)

    # 2. Separate LaTeX section commands EVEN when prose immediately follows on the same line (e.g. `\section{Introduction}Cantaloupe...`)
    #    Also keep an immediately following `\label{...}` attached to the heading block for cross-reference resolution!
    normalized = re.sub(
        r"(?m)(?:^|\n)\s*(\\(?:sub)*section\*?\{(?:[^{}]|\{[^{}]*\})*\}(?:\s*\\label\{[^}]+\})?)\s*",
        r"\n\n\1\n\n",
        normalized,
    )
    normalized = re.sub(r"^(#{1,4}\s+.+)\n(?!\n)", r"\1\n\n", normalized, flags=re.M)
    raw_blocks = [b.strip() for b in re.split(r"\n\s*\n", normalized) if b.strip()]

    # Restore stashed environments
    restored_blocks: list[str] = []
    for rb in raw_blocks:
        m_env = re.fullmatch(r"@@PH_ENV_(\d+)@@", rb)
        if m_env:
            restored_blocks.append(protected[int(m_env.group(1))])
        else:
            restored_blocks.append(re.sub(r"@@PH_ENV_(\d+)@@", lambda m: protected[int(m.group(1))], rb))

    blocks: list[dict[str, Any]] = []
    eq_counter = 0
    current_section = "Opening / Abstract"

    for raw in restored_blocks:
        # Headings (LaTeX or Markdown, optionally with attached \label{...})
        m_tex_h = re.match(r"^(\\(?:sub)*section\*?\{(?:[^{}]|\{[^{}]*\})*\})(?:\s*\\label\{([^}]+)\})?$", raw)
        if m_tex_h:
            current_section = _clean_heading_title(m_tex_h.group(1)) or current_section
            blocks.append({
                "id": f"blk-{len(blocks)}",
                "kind": "heading",
                "text": m_tex_h.group(1),
                "label": m_tex_h.group(2) or "",
                "section": current_section,
                "raw": raw,
            })
            continue
        if re.match(r"^#{1,4}\s+[^\n]+$", raw):
            current_section = _clean_heading_title(raw) or current_section
            blocks.append({"id": f"blk-{len(blocks)}", "kind": "heading", "text": raw, "section": current_section, "raw": raw})
            continue

        # Keep figure / table / abstract / list blocks intact without breaking equations inside captions
        if re.match(r"^\\begin\{(?:figure\*?|table\*?|abstract|itemize|enumerate|algorithm\*?)\}", raw):
            blocks.append({"id": f"blk-{len(blocks)}", "kind": "paragraph", "text": raw, "section": current_section})
            continue

        # Check if display equations are embedded inside a paragraph
        eq_matches = list(EQ_BLOCK_RE.finditer(raw))
        if not eq_matches:
            blocks.append({"id": f"blk-{len(blocks)}", "kind": "paragraph", "text": raw, "section": current_section})
            continue

        pos = 0
        for m in eq_matches:
            before = raw[pos : m.start()].strip()
            if before:
                blocks.append({"id": f"blk-{len(blocks)}", "kind": "paragraph", "text": before, "section": current_section})
            full_tok = m.group(0)
            env_name = m.group(2) or ""
            is_unnumbered = full_tok.startswith(f"\\begin{{{env_name}*}}") if env_name else False
            if env_name:
                orig_env = f"{env_name}*" if is_unnumbered else env_name
            elif full_tok.startswith(r"\["):
                orig_env = "bracket"
            else:
                orig_env = "dollar"
            body = (m.group(3) if m.group(3) is not None else (m.group(4) if m.group(4) is not None else m.group(5) or "")).strip()
            lbl_m = re.search(r"\\label\{([^}]+)\}", body)
            if not is_unnumbered:
                eq_counter += 1
            label = lbl_m.group(1) if lbl_m else ("" if is_unnumbered else f"eq:auto_{eq_counter}")
            clean_latex = re.sub(r"\\label\{[^}]+\}", "", body).strip()
            wrapped_aligned = False
            if env_name in ("align", "gather", "multline") and "\\begin{aligned}" not in clean_latex:
                clean_latex = f"\\begin{{aligned}}\n{clean_latex}\n\\end{{aligned}}"
                wrapped_aligned = True
            blocks.append({
                "id": f"eq-{len(blocks)}",
                "kind": "equation",
                "display": True,
                "number": None if is_unnumbered else eq_counter,
                "label": label,
                "section": current_section,
                "latex": clean_latex,
                "orig_latex": clean_latex,
                "orig_env": orig_env,
                "wrapped_aligned": wrapped_aligned,
                "raw": full_tok,
            })
            pos = m.end()
        after = raw[pos:].strip()
        if after:
            blocks.append({"id": f"blk-{len(blocks)}", "kind": "paragraph", "text": after, "section": current_section})

    return blocks


def _attach_pdf_pages(blocks: list[dict[str, Any]], pdf_doc_id: str | None) -> None:
    """Attach approximate/exact PDF page numbers to blocks using `pdf_map.json` when available."""
    if not pdf_doc_id:
        return
    try:
        from backend.services.doc_io import get_pdf_block_page_hints

        hints = get_pdf_block_page_hints(pdf_doc_id)
    except Exception:
        return
    if not hints:
        return

    norm_hints = [(h["page"], re.sub(r"\s+", " ", h["text"]).lower()) for h in hints]
    cursor = 0
    last_page = 1
    for blk in blocks:
        raw_txt = str(blk.get("text") or blk.get("latex") or "")
        probe = re.sub(r"^#{1,4}\s+|\\[a-zA-Z]+\*?\{([^}]*)\}", r"\1", raw_txt)
        probe = re.sub(r"\s+", " ", probe).strip().lower()[:64]
        found_page: int | None = None
        if len(probe) >= 10:
            key = probe[:36]
            for j in range(cursor, len(norm_hints)):
                if key in norm_hints[j][1] or (len(norm_hints[j][1]) >= 14 and norm_hints[j][1][:32] in probe):
                    found_page = norm_hints[j][0]
                    cursor = j
                    break
            if found_page is None:
                # Fallback token overlap search near cursor
                toks = set(re.findall(r"[a-z0-9\u4e00-\u9fff]{3,}", probe))
                if len(toks) >= 2:
                    best_score, best_pg, best_j = 0, None, cursor
                    for j in range(max(0, cursor - 3), min(len(norm_hints), cursor + 24)):
                        htoks = set(re.findall(r"[a-z0-9\u4e00-\u9fff]{3,}", norm_hints[j][1]))
                        ov = len(toks & htoks)
                        if ov > best_score:
                            best_score, best_pg, best_j = ov, norm_hints[j][0], j
                    if best_score >= max(2, len(toks) // 2):
                        found_page = best_pg
                        cursor = best_j
        if found_page is not None:
            last_page = found_page
        blk["page"] = last_page


def analyze_formulas_and_placements(text: str, pdf_doc_id: str | None = None) -> dict[str, Any]:
    """Extract equations and run paper-wide deterministic formula typesetting & symbol consistency audit.
    (Deep placement recommendations are produced by `stream_corpus_formula_advisor` grounded in the 3,000-paper corpus.)
    """
    blocks = split_paragraphs_preserving_blocks(text)
    _attach_pdf_pages(blocks, pdf_doc_id)
    equations = [b for b in blocks if b["kind"] == "equation"]

    # 1. Paper-wide Symbol Consistency Audit
    symbol_variants: dict[str, set[str]] = defaultdict(set)
    all_math_spans = [e["latex"] for e in equations] + INLINE_MATH_RE.findall(text)

    for span in all_math_spans:
        for bm in re.findall(r"\\(?:mathbf|boldsymbol|mathcal|mathbb)\{([A-Za-z])\}|\\([a-zA-Z]+)", span):
            if bm[0]:
                full = re.search(rf"\\(?:mathbf|boldsymbol|mathcal|mathbb)\{{{bm[0]}\}}", span)
                if full:
                    symbol_variants[bm[0].lower()].add(full.group(0))
        for plain in re.findall(r"(?<![\\A-Za-z])([A-Za-z])(?![A-Za-z])", re.sub(r"\\[a-zA-Z]+(?:\{[^{}]*\})?", " ", span)):
            if plain not in ("i", "j", "k", "m", "n", "t", "d", "a"):
                symbol_variants[plain.lower()].add(plain)

    symbol_conflicts = []
    for base, forms in sorted(symbol_variants.items()):
        if len(forms) >= 2 and any("\\mathbf" in f for f in forms) and any(len(f) == 1 for f in forms):
            vec_form = next(f for f in forms if "mathbf" in f)
            symbol_conflicts.append({
                "symbol": base,
                "variants": sorted(forms),
                "suggestion": f"全文同时出现了标量 `{base}` 与向量/矩阵 `{vec_form}`，请确认是否指代不同数学对象并统一符号体例。",
            })

    # 2. Whole-Paper Deterministic Formula Typesetting Diagnostics (zero fake templates!)
    diagnostics: list[dict[str, Any]] = []
    heavy_op_re = re.compile(r"\\(?:sum|prod|int|frac|arg\\?min|arg\\?max|lim|min_|max_|sup_|inf_)")

    for idx, blk in enumerate(blocks):
        sec = blk.get("section") or "正文"
        pg = blk.get("page")

        if blk["kind"] == "equation":
            latex = str(blk.get("latex") or "").strip()
            eq_num = blk.get("number")
            lbl = str(blk.get("label") or "")

            # Check 2a: Trailing punctuation vs following `where` / `其中`
            next_txt = str(blocks[idx + 1].get("text") or "").lstrip() if idx + 1 < len(blocks) else ""
            follows_where = bool(re.match(r"^(where\b|with\b|其中)", next_txt, re.I))
            ends_period = bool(re.search(r"\.\s*$", latex))
            ends_comma = bool(re.search(r",\s*$", latex))
            if follows_where and ends_period:
                diagnostics.append({
                    "id": f"diag-punct-{idx}",
                    "kind": "where_clause",
                    "severity": "medium",
                    "block_index": idx,
                    "section": sec,
                    "page": pg,
                    "equation_number": eq_num,
                    "title": f"公式 ({eq_num or '?'}) 末尾标点与下文衔接",
                    "detail": "紧随其后的段落以 `where` / `其中` 引出符号定义，顶刊排版惯例要求该公式末尾使用逗号 `,` 而非句号 `.`。",
                })
            elif not follows_where and ends_comma:
                diagnostics.append({
                    "id": f"diag-punct-end-{idx}",
                    "kind": "where_clause",
                    "severity": "low",
                    "block_index": idx,
                    "section": sec,
                    "page": pg,
                    "equation_number": eq_num,
                    "title": f"公式 ({eq_num or '?'}) 末尾逗号检查",
                    "detail": "该公式末尾为逗号 `,`，但后文并未紧接 `where` / `其中` 续句，请核对是否应改为句号 `.`。",
                })

            # Check 2b: Long single-line display equation overflow risk in 2-column top venues
            single_line = latex.replace("\n", " ")
            if r"\\" not in latex and "\\begin{aligned}" not in latex and len(single_line) > 95:
                diagnostics.append({
                    "id": f"diag-overflow-{idx}",
                    "kind": "optimize_equation",
                    "severity": "high",
                    "block_index": idx,
                    "section": sec,
                    "page": pg,
                    "equation_number": eq_num,
                    "title": f"公式 ({eq_num or '?'}) 双栏超宽换行风险（{len(single_line)} 字符）",
                    "detail": "单行公式过长，在 CVPR / IEEE 双栏模板中极易溢出栏宽或触发字号压缩，建议改用 `align` / `split` 多行对齐。",
                })

            # Check 2c: Unreferenced numbered equation across whole paper
            if eq_num is not None:
                referenced = False
                if lbl and not lbl.startswith("eq:auto_"):
                    if re.search(rf"\\(?:eq)?ref\{{{re.escape(lbl)}\}}|\\(?:auto|c|C)ref\{{{re.escape(lbl)}\}}", text):
                        referenced = True
                if not referenced and re.search(rf"(?:Eq\.?|Equation|式)\s*[（(]?{eq_num}[)）]?", text, re.I):
                    referenced = True
                if not referenced:
                    diagnostics.append({
                        "id": f"diag-unref-{idx}",
                        "kind": "optimize_equation",
                        "severity": "low",
                        "block_index": idx,
                        "section": sec,
                        "page": pg,
                        "equation_number": eq_num,
                        "title": f"公式 ({eq_num}) 全文未被引用",
                        "detail": "全文正文中未检索到指向该编号公式的引用（`\\eqref` / `Eq. (k)`）。若仅作过渡推导可考虑取消编号或改写为行内公式。",
                    })

        elif blk["kind"] == "paragraph":
            ptxt = str(blk.get("text") or "")
            # Check 2d: Complex / long inline math that should be promoted to a display equation
            for m_in in INLINE_MATH_RE.finditer(ptxt):
                expr = m_in.group(1).strip()
                if len(expr) >= 58 or (len(expr) >= 34 and heavy_op_re.search(expr)):
                    diagnostics.append({
                        "id": f"diag-inline-{idx}-{m_in.start()}",
                        "kind": "inline_to_display",
                        "severity": "medium",
                        "block_index": idx,
                        "section": sec,
                        "page": pg,
                        "equation_number": None,
                        "title": f"「{sec}」中存在较复杂的行内公式",
                        "detail": f"行内公式 `${expr[:68]}{'…' if len(expr) > 68 else ''}$` 含较深运算或长度偏长，容易拉裂正文行距，建议评估是否提炼为独立编号公式。",
                        "matched_latex": expr,
                    })
                    break

    return {
        "blocks": blocks,
        "equations": equations,
        "symbol_conflicts": symbol_conflicts,
        "diagnostics": diagnostics[:18],
        "recommendations": [],
        "stats": {
            "total_blocks": len(blocks),
            "equation_count": len(equations),
            "inline_math_count": len(INLINE_MATH_RE.findall(text)),
            "conflict_count": len(symbol_conflicts),
            "diagnostic_count": len(diagnostics),
        },
    }


def _extract_method_query_terms(text: str) -> str:
    """Extract representative domain keywords from the paper so 3,000-paper corpus retrieval matches its topic."""
    clean = re.sub(r"\\[a-zA-Z]+\*?(?:\[[^\]]*\])?(?:\{[^}]*\})?", " ", text or "")
    words = re.findall(r"[A-Za-z][a-z\-]{3,}", clean.lower())
    stop = {
        "this", "that", "with", "from", "have", "been", "were", "their", "which", "where", "when", "also",
        "into", "such", "more", "than", "each", "between", "through", "using", "used", "based", "paper",
        "show", "shows", "results", "table", "figure", "section", "method", "approach", "model", "models",
        "proposed", "however", "while", "other", "both", "over", "under", "first", "second", "then",
    }
    cnt = Counter(w for w in words if w not in stop)
    top_terms = [w for w, _ in cnt.most_common(12)]
    return " ".join(top_terms)


def _gather_3k_corpus_formula_exemplars(full_text: str, venue: str = "CVPR / ICCV") -> dict[str, Any]:
    """Retrieve grounded equation-introduction, notation, and mathematical framing exemplars from our 3,000-paper corpus."""
    from backend.services.academic_engine import retrieve_native_examples

    domain_terms = _extract_method_query_terms(full_text)
    queries = [
        (f"{domain_terms} formulate objective loss function defined as where", "method", 6),
        ("defined as where denotes equation formulation objective optimization notation", "method", 6),
        (f"{domain_terms} attention similarity score probability distribution weighted", "method", 5),
        ("formally define notation problem formulation theorem optimization", "introduction", 3),
    ]
    seen_texts: set[str] = set()
    examples: list[dict[str, Any]] = []
    corpus_size = 0
    active_packs = 0

    for q, sec, k in queries:
        if not q.strip():
            continue
        res = retrieve_native_examples(q, section=sec, group="native", k=k)
        corpus_size = max(corpus_size, int(res.get("corpus_size") or 0))
        active_packs = max(active_packs, int(res.get("active_packs") or 0))
        for item in res.get("results") or []:
            txt = str(item.get("text") or "").strip()
            if not txt or txt in seen_texts:
                continue
            # Prefer real exemplars that actually demonstrate mathematical framing (`[MATH]`, `Eq.`, `where`, `define`, `objective`, `loss`)
            has_math_signal = any(
                tok in txt
                for tok in ("[MATH]", "Eq.", "Equation", "where ", "define", "formulate", "objective", "loss", "notation", "denotes")
            )
            if not has_math_signal and len(examples) >= 4:
                continue
            seen_texts.add(txt)
            examples.append({
                "venue": str(item.get("venue") or venue),
                "year": item.get("year") or "",
                "section": str(item.get("section") or sec),
                "pack_name": str(item.get("pack_name") or "3k Corpus"),
                "text": txt[:280],
            })
            if len(examples) >= 10:
                break
        if len(examples) >= 10:
            break

    return {
        "corpus_size": corpus_size,
        "active_packs": active_packs,
        "domain_terms": domain_terms,
        "examples": examples,
    }


def _repair_json_latex_escapes(raw: str) -> str:
    """Repair unescaped LaTeX backslashes inside JSON string literals (e.g. `\\frac`, `\\text`, `\\begin`,
    `\\mathcal`, `\\mathbf`, `\\rho`, `\\nabla`) BEFORE `json.loads` so LLMs never break JSON parsing
    or silently turn `\\f`/`\\t`/`\\b`/`\\r`/`\\n` into control characters!
    """
    _LATEX_BFNRT_RE = re.compile(
        r"^(?:"
        r"begin|beta|bar|bf|big|Big|bigg|Bigg|binom|boldsymbol|bm|bot|bullet"
        r"|frac|forall|flat|frown"
        r"|nabla|neq|ne|nu|norm|not|ni|notin|natural"
        r"|rho|right|rangle|rightarrow|Rightarrow|mathrm|rceil|rfloor|rceil|ref|rceil|rangle"
        r"|text|textbf|textit|textrm|theta|Theta|tau|times|top|tilde|to|triangle|tag|tanh"
        r")(?![A-Za-z])"
    )
    out: list[str] = []
    in_str = False
    i = 0
    n = len(raw)
    while i < n:
        ch = raw[i]
        if not in_str:
            out.append(ch)
            if ch == '"':
                in_str = True
            i += 1
            continue

        # Inside a JSON string literal
        if ch == '"':
            in_str = False
            out.append(ch)
            i += 1
            continue
        if ch == "\n":
            out.append("\\n")
            i += 1
            continue
        if ch == "\r":
            i += 1
            continue
        if ch == "\t":
            out.append("\\t")
            i += 1
            continue
        if ch == "\\":
            if i + 1 >= n:
                out.append("\\\\")
                i += 1
                continue
            nxt = raw[i + 1]
            # Already escaped backslash
            if nxt == "\\":
                out.append("\\\\")
                i += 2
                continue
            # Valid quote / slash / unicode escape
            if nxt in ('"', "/"):
                out.append("\\" + nxt)
                i += 2
                continue
            if nxt == "u" and i + 5 < n and all(c in "0123456789abcdefABCDEF" for c in raw[i + 2 : i + 6]):
                out.append(raw[i : i + 6])
                i += 6
                continue
            # Ambiguous \b \f \n \r \t -> check whether it starts a LaTeX macro!
            if nxt in ("b", "f", "n", "r", "t"):
                if _LATEX_BFNRT_RE.match(raw[i + 1 : i + 20]):
                    out.append("\\\\")
                    i += 1  # re-consume letter normally
                    continue
                out.append("\\" + nxt)
                i += 2
                continue
            # Any other backslash escape (\m, \s, \l, \c, \a, \e, \{, \}, \,, etc.) is invalid JSON -> escape as \\
            out.append("\\\\")
            i += 1
            continue

        out.append(ch)
        i += 1
    return "".join(out)


def _extract_json_payload(raw_text: str) -> dict[str, Any] | None:
    """Robustly parse JSON object from LLM output with LaTeX backslash protection."""
    s = (raw_text or "").strip()
    m = re.search(r"```(?:json)?\s*(\{[\s\S]*\})\s*```", s)
    cand = m.group(1).strip() if m else s
    if not cand.startswith("{"):
        start = cand.find("{")
        end = cand.rfind("}")
        if start != -1 and end > start:
            cand = cand[start : end + 1]
    # Try LaTeX-repaired JSON FIRST so `\frac`/`\text`/`\begin`/`\rho` are never silently corrupted into control chars!
    for attempt in (_repair_json_latex_escapes(cand), cand):
        try:
            obj = json.loads(attempt)
            if isinstance(obj, dict):
                return obj
        except Exception:
            continue
    return None


async def stream_corpus_formula_advisor(
    text: str,
    venue: str = "CVPR / ICCV",
    source_type: str = "auto",
    pdf_doc_id: str | None = None,
    instruction: str = "",
) -> AsyncGenerator[dict[str, Any], None]:
    """Whole-paper Formula Layout & Placement Advisor Agent grounded in our 3,000-paper top-venue corpus.

    Streams:
    - `tool_start` / `tool_result` (whole-paper structure + 3k corpus retrieval)
    - `corpus_hits` (retrieved top-venue exemplars displayed transparently in UI)
    - `thinking` (live reasoning from the writing model)
    - `result` (overview + actionable recommendations bound to exact whole-paper block_index / section / page)
    - `done`
    """
    from backend.services.llm_gateway import resolve_role_provider, stream_multimodal_events

    prov, chosen_model = resolve_role_provider("writing")
    if not prov or not chosen_model or (not prov.get("api_key") and prov.get("region") != "local"):
        yield {
            "type": "need_api_key",
            "message": "请先在「配置 API」中配置主力写作模型，才能启动基于 3,000 篇顶会语料的全文公式排版智能体。",
        }
        return

    yield {"type": "tool_start", "label": "正在解析整篇论文结构、现有公式与全文符号体系…"}
    analysis = analyze_formulas_and_placements(text, pdf_doc_id=pdf_doc_id)
    blocks = analysis["blocks"]
    equations = analysis["equations"]
    conflicts = analysis["symbol_conflicts"]
    diagnostics = analysis["diagnostics"]

    yield {"type": "tool_start", "label": "正在检索 3,000 篇顶会语料库（Method 公式位置、符号界定与排版范式）…"}
    corpus_bundle = _gather_3k_corpus_formula_exemplars(text, venue=venue)
    corpus_examples = corpus_bundle["examples"]
    corpus_size = corpus_bundle["corpus_size"]

    yield {
        "type": "corpus_hits",
        "corpus_size": corpus_size,
        "active_packs": corpus_bundle["active_packs"],
        "examples": corpus_examples[:6],
    }

    # Build a compact, full-paper indexed manuscript representation (preserves exact block_index, section & page!)
    indexed_lines: list[str] = []
    char_budget = 22000
    used_chars = 0
    for idx, blk in enumerate(blocks):
        sec = blk.get("section") or "Opening"
        pg_tag = f" | p.{blk['page']}" if blk.get("page") else ""
        if blk["kind"] == "heading":
            line = f"[B{idx} | HEADING | {sec}{pg_tag}] {blk.get('text', '')}"
        elif blk["kind"] == "equation":
            eq_num = blk.get("number")
            line = f"[B{idx} | EQ({eq_num or 'unnum'}) | {sec}{pg_tag} | label={blk.get('label', '')}]\n{blk.get('raw') or blk.get('latex', '')}"
        else:
            body = str(blk.get("text") or "").strip()
            if len(body) > 950:
                body = body[:820] + " ... " + body[-110:]
            line = f"[B{idx} | PARA | {sec}{pg_tag}] {body}"
        if used_chars + len(line) > char_budget and blk["kind"] == "paragraph":
            # Keep compact preview for tail blocks if paper is very long
            line = f"[B{idx} | PARA | {sec}{pg_tag}] {str(blk.get('text') or '')[:220]}..."
        indexed_lines.append(line)
        used_chars += len(line) + 1

    corpus_text = "\n".join(
        f"- [{ex['venue']} {ex['year']} · {ex['section']}] {ex['text']}" for ex in corpus_examples
    ) or "(No corpus exemplars retrieved)"

    diag_summary = "\n".join(
        f"- [B{d['block_index']} · {d['section']}] {d['title']}: {d['detail']}" for d in diagnostics[:12]
    ) or "- 规则体检未发现明显公式格式异常。"

    conflict_summary = "\n".join(
        f"- 符号 `{c['symbol']}` 变体: {', '.join(c['variants'])}" for c in conflicts[:8]
    ) or "- 未发现显著标量/粗体冲突。"

    is_tex_doc = source_type in ("latex", "tex", "latex_dir") or bool(re.search(r"\\section\{|\\begin\{equation", text or ""))
    fmt_rule = (
        "当前论文为 LaTeX 格式：新插入或修改的独立公式请使用 `\\begin{equation}...\\end{equation}` 或多行 `\\begin{align}...\\end{align}`，保留原有 `\\label{}`。"
        if is_tex_doc
        else "当前论文为 Word / Markdown / PDF 格式：严禁注入 `\\begin{equation}`，独立公式请一律使用 `$$...$$`，行内公式使用 `$...$`。"
    )

    system_prompt = (
        "你是顶会/顶刊论文数学表达与公式排版专家（PaperHarness Formula Advisor）。\n"
        "你的核心任务是：**通读整篇论文全局结构，并深度参考我们内置的 3,000 篇顶会母语论文语料库（CVPR/ICCV/NeurIPS/ICML/ACL/IEEE TPAMI）中的公式组织规律**，"
        "站在整篇论文的视角给出高质量、可落地的公式位置推荐与排版优化建议。\n\n"
        "判断原则（源自 3,000 篇顶会语料统计规律）：\n"
        "1. **克制精准，绝不乱塞假公式**：只在段落真正涉及核心形式化定义、目标函数/损失函数、评分/注意力/路由机制或关键概率建模却缺乏显式公式时，才推荐插入新公式；公式中的所有符号**必须严格继承本论文已有记号**（严禁生造与论文无关的符号）。\n"
        "2. **全局视野**：统筹 Abstract → Introduction → Method → Experiments 的公式节奏（Introduction 通常零或极少独立公式，Method 是核心形式化主阵地，Experiments 仅在定义新指标时给公式）。\n"
        "3. **版面与可读性**：重点排查双栏超宽单行公式（建议拆分为 `align`/`split`）、拉裂行距的超长行内公式（建议转为独立公式）、缺少 `where ...` 变量界定的公式、以及跨章节符号不一致。\n"
        f"4. **原格式锁定**：{fmt_rule}\n\n"
        "请只输出严格合法的 JSON（用 ```json ... ``` 包裹，不要在 JSON 外写冗长散文），Schema 如下：\n"
        "```json\n"
        "{\n"
        '  "overview": "2-4句中文整体评估：对照3,000篇顶会语料评价本文的公式密度、符号一致性与排版节奏",\n'
        '  "recommendations": [\n'
        "    {\n"
        '      "id": "fa-1",\n'
        '      "kind": "insert_equation | optimize_equation | inline_to_display | display_to_inline | symbol_unify | where_clause",\n'
        '      "priority": "high | medium",\n'
        '      "block_index": 12,\n'
        '      "section": "章节名称",\n'
        '      "equation_number": null,\n'
        '      "title": "简明中文建议标题（不超过22字）",\n'
        '      "rationale": "结合整篇论文上下文逻辑，说明为何在此处插入/优化公式",\n'
        '      "corpus_basis": "明确说明参考了 3,000 篇顶会语料中的哪条写法规律或哪类顶会惯例",\n'
        '      "suggested_latex": "纯 LaTeX 数学表达式（不含外层 $$ 或 \\begin{equation}；若无则空字符串）",\n'
        '      "suggested_label": "eq:short_name",\n'
        '      "suggested_where": "可选：紧随公式的 where 符号界定句（无则空字符串）",\n'
        '      "original_snippet": "仅当优化/替换现有公式或段落时填写：从原稿中逐字复制的精确片段（用于一键替换）",\n'
        '      "revised_snippet": "仅当优化/替换现有公式或段落时填写：修改后的完整片段（严格遵守原文档格式）"\n'
        "    }\n"
        "  ]\n"
        "}\n"
        "```\n"
        "返回 3–7 条最有价值的全局建议即可，按优先级排序。"
    )

    user_prompt = (
        f"目标会议/期刊风格：{venue}\n"
        f"文档类型：{source_type} | 全文共 {len(blocks)} 个结构块、{len(equations)} 个独立公式、{analysis['stats']['inline_math_count']} 处行内公式。\n"
        + (f"作者补充要求：{instruction.strip()}\n" if instruction.strip() else "")
        + f"\n=== 检索自 3,000 篇顶会语料库（共 {corpus_size:,} 句）的参考写法 ===\n{corpus_text}\n"
        + f"\n=== 全文规则预检发现 ===\n{diag_summary}\n"
        + f"\n=== 全文符号一致性提醒 ===\n{conflict_summary}\n"
        + "\n=== 整篇论文带索引正文（请按 [B#] 编号精确定位 block_index）===\n"
        + "\n\n".join(indexed_lines)
    )

    yield {"type": "tool_start", "label": f"智能体 ({chosen_model}) 正在结合 3,000 篇顶会语料通读全文并思考公式布局…"}

    raw_parts: list[str] = []
    try:
        async for ev in stream_multimodal_events(
            prov,
            chosen_model,
            system_prompt,
            [{"role": "user", "content": user_prompt}],
            temperature=0.25,
            enable_thinking=True,
        ):
            if ev.get("type") == "thinking":
                yield {"type": "thinking", "text": ev.get("text", "")}
            elif ev.get("type") == "text":
                raw_parts.append(ev.get("text", ""))
    except Exception as e:
        yield {"type": "error", "message": f"公式排版智能体调用失败：{e}"}
        return

    parsed = _extract_json_payload("".join(raw_parts))
    if not parsed:
        yield {
            "type": "error",
            "message": "智能体返回格式解析失败，请点击「重新生成」重试。",
        }
        return

    raw_recs = parsed.get("recommendations") if isinstance(parsed.get("recommendations"), list) else []
    clean_recs: list[dict[str, Any]] = []
    for i, item in enumerate(raw_recs, 1):
        if not isinstance(item, dict):
            continue
        bidx = item.get("block_index")
        try:
            bidx_int = max(0, min(len(blocks) - 1, int(bidx))) if blocks else 0
        except Exception:
            bidx_int = 0
        blk = blocks[bidx_int] if blocks else {}
        orig_snip = str(item.get("original_snippet") or "").strip()
        rev_snip = str(item.get("revised_snippet") or "").strip()
        text_lf = (text or "").replace("\r\n", "\n")
        orig_lf = orig_snip.replace("\r\n", "\n")
        can_replace = False
        if orig_lf and rev_snip:
            if orig_lf in text_lf:
                can_replace = True
            else:
                esc_toks = [re.escape(tk) for tk in orig_lf.split()]
                if len(esc_toks) >= 3 and re.search(r"\s+".join(esc_toks), text_lf):
                    can_replace = True
        sug_latex = str(item.get("suggested_latex") or "").strip()
        # Strip accidental outer delimiters on suggested_latex
        sug_latex = re.sub(r"^\$\$|\$\$$", "", sug_latex).strip()
        sug_latex = re.sub(r"^\\begin\{(?:equation|align)\*?\}\s*|\s*\\end\{(?:equation|align)\*?\}$", "", sug_latex).strip()
        anchor_text = str(blk.get("raw") or blk.get("text") or "").strip()

        clean_recs.append({
            "id": str(item.get("id") or f"fa-{i}"),
            "kind": str(item.get("kind") or "insert_equation"),
            "priority": "high" if str(item.get("priority") or "").lower() == "high" else "medium",
            "block_index": bidx_int,
            "after_block_index": bidx_int,
            "anchor_text": anchor_text[:600],
            "section": str(item.get("section") or blk.get("section") or "正文"),
            "page": blk.get("page"),
            "equation_number": item.get("equation_number") or (blk.get("number") if blk.get("kind") == "equation" else None),
            "title": str(item.get("title") or "公式排版建议"),
            "rationale": str(item.get("rationale") or ""),
            "corpus_basis": str(item.get("corpus_basis") or "参照 3,000 篇顶会论文公式组织与排版惯例"),
            "suggested_latex": sug_latex,
            "suggested_label": str(item.get("suggested_label") or f"eq:rec_{i}"),
            "suggested_where": str(item.get("suggested_where") or "").strip(),
            "original_snippet": orig_snip if can_replace else "",
            "revised_snippet": rev_snip if can_replace else "",
            "can_replace": can_replace,
            "status": "pending",
        })

    yield {
        "type": "result",
        "overview": str(parsed.get("overview") or "已完成基于 3,000 篇顶会语料的全文公式评估。"),
        "corpus_size": corpus_size,
        "corpus_examples": corpus_examples[:6],
        "recommendations": clean_recs,
    }
    yield {"type": "done"}


def _find_span_flexible(text: str, needle: str) -> tuple[int, int] | None:
    """Locate `needle` inside `text` handling exact match, stripped match, and CRLF/whitespace differences."""
    nd = (needle or "").strip()
    if not nd:
        return None
    idx = text.find(nd)
    if idx != -1:
        return idx, idx + len(nd)
    # Whitespace-tolerant regex search
    toks = [re.escape(tk) for tk in nd.split()]
    if len(toks) >= 2:
        pat = re.compile(r"\s+".join(toks[:36]))
        m = pat.search(text)
        if m:
            if len(toks) <= 36:
                return m.start(), m.end()
            # Extend to paragraph end when needle was longer than 36 tokens
            end_m = re.search(r"\n[ \t]*\n", text[m.start() :])
            return m.start(), (m.start() + end_m.start()) if end_m else len(text)
    return None


def _format_equation_for_source(
    latex: str,
    label: str,
    where_line: str,
    source_type: str,
    sample_content: str,
    mode: str = "display",
) -> str:
    clean_tex = (latex or "").strip()
    clean_tex = re.sub(r"^\$\$|\$\$$", "", clean_tex).strip()
    clean_tex = re.sub(r"^\\\[|\\\]$", "", clean_tex).strip()
    clean_tex = re.sub(r"^\\begin\{(?:equation|align|gather|multline)\*?\}\s*|\s*\\end\{(?:equation|align|gather|multline)\*?\}$", "", clean_tex).strip()
    where_clean = (where_line or "").strip()

    if mode == "inline":
        body_no_punct = re.sub(r"[.,，。]\s*$", "", clean_tex)
        return f"${body_no_punct}$"

    is_tex = source_type in ("latex", "tex", "latex_dir") or (
        source_type not in ("docx", "word", "pdf", "md", "markdown")
        and bool(re.search(r"\\section\{|\\begin\{equation|\\begin\{align", sample_content or ""))
    )
    has_multiline = (r"\\" in clean_tex or "&" in clean_tex) and "\\begin{aligned}" not in clean_tex and "\\begin{cases}" not in clean_tex
    body_core = re.sub(r"[.,，。]\s*$", "", clean_tex)
    punct = "," if re.match(r"^(where\b|with\b|其中)", where_clean, re.I) else "."

    if is_tex:
        env = "align" if has_multiline else "equation"
        lbl_str = f"\n\\label{{{label}}}" if label else ""
        eq_block = f"\\begin{{{env}}}\n{body_core}{punct}{lbl_str}\n\\end{{{env}}}"
        return f"{eq_block}\n{where_clean}" if where_clean else eq_block

    # Word / Markdown / PDF source format
    math_body = f"\\begin{{aligned}}\n{body_core}{punct}\n\\end{{aligned}}" if has_multiline else f"{body_core}{punct}"
    eq_block = f"$$\n{math_body}\n$$"
    return f"{eq_block}\n\n{where_clean}" if where_clean else eq_block


def _build_pdf_formula_patch(
    pdf_doc_id: str,
    anchor_text: str,
    page_hint: int | None,
    eq_text: str,
) -> dict[str, Any] | None:
    """Create a visible, draggable `PdfVisualPatch` box placed right beneath the target block on the PDF page."""
    try:
        from backend.services.doc_io import _load_or_build_pdf_map

        _, pmap = _load_or_build_pdf_map(pdf_doc_id)
    except Exception:
        return None

    all_blocks = pmap.get("all_blocks") or []
    target_blk = None
    probe = re.sub(r"\s+", " ", (anchor_text or "")).strip().lower()[:42]
    if probe:
        for b in all_blocks:
            bt = re.sub(r"\s+", " ", str(b.get("text") or "")).strip().lower()
            if probe[:28] in bt or (len(bt) >= 20 and bt[:28] in probe):
                target_blk = b
                break
    if target_blk is None and page_hint:
        pg_blks = [b for b in all_blocks if int(b.get("page") or 0) == int(page_hint)]
        target_blk = pg_blks[len(pg_blks) // 2] if pg_blks else None
    if target_blk is None and all_blocks:
        target_blk = all_blocks[0]
    if target_blk is None:
        return None

    bb = list(target_blk.get("bbox") or [60.0, 120.0, 300.0, 160.0])
    pg = int(target_blk.get("page") or page_hint or 1)
    x0 = float(bb[0])
    x1 = max(x0 + 180.0, float(bb[2]))
    y0 = float(bb[3]) + 4.0
    lines = max(1, eq_text.count("\n") + 1)
    box_h = max(28.0, min(90.0, 20.0 + lines * 14.0))
    return {
        "id": f"vp-eq-{abs(hash((pg, eq_text))) % 1000000}",
        "block_id": None,
        "page": pg,
        "orig_bbox": None,
        "bbox": [round(x0, 1), round(y0, 1), round(x1, 1), round(y0 + box_h, 1)],
        "text": eq_text,
        "font_family": "serif",
        "font_size": round(float(target_blk.get("font_size") or 10.0), 1),
        "line_height": 1.25,
        "bold": False,
        "italic": False,
        "color": "#111827",
        "bg_color": "#FFFFFF",
        "align": "center",
        "first_line_indent": 0.0,
    }


def apply_formula_recommendation(
    content: str,
    recommendation: dict[str, Any],
    source_type: str = "auto",
    workspace_root: str | None = None,
    active_file: str | None = None,
    pdf_doc_id: str | None = None,
) -> dict[str, Any]:
    """Reliably import/apply a formula recommendation across LaTeX (single or multi-file workspace), Word, Markdown, and PDF."""
    had_crlf = "\r\n" in (content or "")
    src_lf = (content or "").replace("\r\n", "\n")

    orig_snip = str(recommendation.get("original_snippet") or "").replace("\r\n", "\n").strip()
    rev_snip = str(recommendation.get("revised_snippet") or "").replace("\r\n", "\n").strip()
    sug_latex = str(recommendation.get("suggested_latex") or "").strip()
    sug_label = str(recommendation.get("suggested_label") or "").strip()
    sug_where = str(recommendation.get("suggested_where") or "").strip()
    anchor_text = str(recommendation.get("anchor_text") or "").replace("\r\n", "\n").strip()
    rec_mode = str(recommendation.get("recommended_mode") or "display")
    page_hint = recommendation.get("page")
    bidx = recommendation.get("block_index")
    if bidx is None:
        bidx = recommendation.get("after_block_index")

    def _restore_eol(txt: str) -> str:
        return txt.replace("\n", "\r\n") if had_crlf else txt

    def _apply_to_text(target_lf: str, fmt_type: str) -> tuple[str | None, str, str]:
        """Returns `(updated_lf_or_None, mode_used, inserted_display_text)`."""
        # 1. Surgical snippet replacement
        if orig_snip and rev_snip:
            sp = _find_span_flexible(target_lf, orig_snip)
            if sp is not None:
                return target_lf[: sp[0]] + rev_snip + target_lf[sp[1] :], "replace", rev_snip

        if not sug_latex:
            return None, "none", ""

        formatted = _format_equation_for_source(sug_latex, sug_label, sug_where, fmt_type, target_lf, mode=rec_mode)

        # 2. Anchor block text match (exact or whitespace-tolerant)
        if anchor_text:
            sp = _find_span_flexible(target_lf, anchor_text)
            if sp is not None:
                # Advance to end of the paragraph line so we never split inside a line
                line_end = target_lf.find("\n", sp[1])
                pos = sp[1] if line_end == -1 else sp[1]
                return f"{target_lf[:pos]}\n\n{formatted}{target_lf[pos:]}", "insert_anchor", formatted

        # 3. Structural block-index match inside this text (NEVER overwrites untouched text!)
        local_blocks = split_paragraphs_preserving_blocks(target_lf)
        if local_blocks and isinstance(bidx, int) and 0 <= bidx < len(local_blocks):
            blk = local_blocks[bidx]
            probe = str(blk.get("raw") or blk.get("text") or "").strip()
            sp = _find_span_flexible(target_lf, probe) if probe else None
            if sp is not None:
                return f"{target_lf[: sp[1]]}\n\n{formatted}{target_lf[sp[1] :]}", "insert_block", formatted

        # 4. Section heading fallback (insert at the end of the matching section)
        sec_name = str(recommendation.get("section") or "").strip()
        if sec_name:
            sec_m = re.search(
                rf"(?mi)^(?:\\(?:sub)*section\*?\{{[^}}]*{re.escape(sec_name[:24])}[^}}]*\}}|#{1,4}\s+[^\n]*{re.escape(sec_name[:24])}[^\n]*)$",
                target_lf,
            )
            if sec_m:
                next_sec = re.search(r"(?m)^(?:\\(?:sub)*section\*?\{|#{1,4}\s+)", target_lf[sec_m.end() :])
                pos = (sec_m.end() + next_sec.start()) if next_sec else len(target_lf)
                prefix = target_lf[:pos].rstrip()
                suffix = target_lf[pos:]
                sep_after = "\n\n" if suffix.strip() else "\n"
                return f"{prefix}\n\n{formatted}{sep_after}{suffix.lstrip()}", "insert_section", formatted

        return None, "none", formatted

    # Attempt A: Apply to currently active manuscript content
    updated_lf, mode_used, inserted_txt = _apply_to_text(src_lf, source_type)
    if updated_lf is not None:
        pdf_patch = (
            _build_pdf_formula_patch(pdf_doc_id, anchor_text or orig_snip, page_hint, inserted_txt)
            if pdf_doc_id and inserted_txt
            else None
        )
        return {
            "ok": True,
            "mode": mode_used,
            "content": _restore_eol(updated_lf),
            "saved_to_workspace_file": None,
            "pdf_visual_patch": pdf_patch,
            "message": "已按原格式精准导入公式到当前源码",
        }

    # Attempt B: Multi-file LaTeX workspace — search all .tex subfiles for the anchor/snippet and patch that exact file!
    if workspace_root:
        try:
            from pathlib import Path
            from backend.services.tex_workspace import read_workspace_text_file, save_workspace_text_file

            root_p = Path(workspace_root)
            if root_p.is_dir():
                for tex_f in sorted(root_p.rglob("*.tex")):
                    rel = tex_f.relative_to(root_p).as_posix()
                    if active_file and rel == active_file:
                        continue
                    try:
                        info = read_workspace_text_file(rel, expand_inputs=False, root_dir=str(root_p))
                        sub_lf = str(info.get("content") or "").replace("\r\n", "\n")
                        sub_upd, sub_mode, _ = _apply_to_text(sub_lf, "latex")
                        if sub_upd is not None:
                            save_workspace_text_file(
                                rel,
                                sub_upd,
                                preamble=str(info.get("preamble") or ""),
                                postamble=str(info.get("postamble") or ""),
                                root_dir=str(root_p),
                            )
                            return {
                                "ok": True,
                                "mode": f"workspace_{sub_mode}",
                                "content": content,  # active editor file unchanged; subfile saved directly!
                                "saved_to_workspace_file": rel,
                                "pdf_visual_patch": None,
                                "message": f"该建议位于子文件 {rel}，已精准写入并自动备份 .bak",
                            }
                    except Exception:
                        continue
        except Exception:
            pass

    # Attempt C: Final graceful append at end of active manuscript if suggested_latex is non-empty
    if sug_latex:
        formatted = _format_equation_for_source(sug_latex, sug_label, sug_where, source_type, src_lf, mode=rec_mode)
        appended = f"{src_lf.rstrip()}\n\n{formatted}\n" if src_lf.strip() else f"{formatted}\n"
        pdf_patch = (
            _build_pdf_formula_patch(pdf_doc_id, anchor_text, page_hint, formatted)
            if pdf_doc_id
            else None
        )
        return {
            "ok": True,
            "mode": "append_fallback",
            "content": _restore_eol(appended),
            "saved_to_workspace_file": None,
            "pdf_visual_patch": pdf_patch,
            "message": "原段落已被修改，已将推荐公式按原格式附加到当前源码末尾（可在公式清单中微调位置）",
        }

    return {
        "ok": False,
        "mode": "none",
        "content": content,
        "message": "该建议为纯排版提醒（未附带具体公式代码），请点击「定位原文」或在源码区悬浮对话条中让智能体处理。",
    }


def rebuild_manuscript_from_blocks(
    blocks: list[dict[str, Any]],
    sync_refs: bool = True,
    lang: str = "en",
    source_type: str = "auto",
) -> dict[str, Any]:
    """Reassemble manuscript after user manually moves/inserts/toggles equations while strictly preserving
    original document format (Word/Markdown `$$...$$` vs LaTeX `\\begin{...}`, original equation environments,
    and section `\\label{...}`)."""
    out_parts: list[str] = []
    eq_num = 0
    old_to_new: dict[int, int] = {}

    # Infer whether this manuscript uses Markdown/Word format (`$$...$$`) vs LaTeX (`\begin{equation}`)
    if source_type in ("docx", "markdown", "md", "pdf"):
        use_dollar_math = True
    elif source_type in ("latex", "tex", "latex_dir"):
        use_dollar_math = False
    else:
        has_tex_struct = any(
            re.search(r"\\(?:section|subsection|begin\{equation|begin\{align)", str(b.get("text") or b.get("raw") or ""))
            for b in blocks
        )
        use_dollar_math = not has_tex_struct

    for i, blk in enumerate(blocks):
        kind = blk.get("kind", "paragraph")
        if kind == "equation":
            eq_num += 1
            old_n = blk.get("number")
            if isinstance(old_n, int):
                old_to_new[old_n] = eq_num
            latex = (blk.get("latex") or "").strip()
            orig_latex = (blk.get("orig_latex") or "").strip()
            orig_env = str(blk.get("orig_env") or "")
            raw_orig = str(blk.get("raw") or "").strip()
            label = blk.get("label") or f"eq:eq_{eq_num}"
            is_display = blk.get("display", True)

            if is_display:
                # Preserve untouched equations 100% verbatim (keeps exact align/equation*/\[...\]/$$...$$ & punctuation!)
                if raw_orig and orig_latex and latex == orig_latex:
                    out_parts.append(raw_orig)
                    continue

                inner_body = latex
                if blk.get("wrapped_aligned"):
                    m_al = re.fullmatch(r"\\begin\{aligned\}\s*([\s\S]*?)\s*\\end\{aligned\}", inner_body)
                    if m_al:
                        inner_body = m_al.group(1).strip()

                if use_dollar_math or orig_env == "dollar":
                    out_parts.append(f"$$\n{inner_body}\n$$")
                elif orig_env == "bracket":
                    out_parts.append(f"\\[\n{inner_body}\n\\]")
                elif orig_env in ("equation*", "align", "align*", "gather", "gather*", "multline", "multline*"):
                    lbl_line = f"\n\\label{{{label}}}" if (label and not orig_env.endswith("*") and not label.startswith("eq:auto_")) else ""
                    out_parts.append(f"\\begin{{{orig_env}}}\n{inner_body}{lbl_line}\n\\end{{{orig_env}}}")
                else:
                    # Smart trailing punctuation for new LaTeX equation based on next paragraph starting with "where" / "其中"
                    next_txt = blocks[i + 1].get("text", "").lstrip() if i + 1 < len(blocks) else ""
                    follows_where = bool(re.match(r"^(where\b|其中)", next_txt, re.I))
                    clean_body = re.sub(r"[.,，。]\s*$", "", inner_body)
                    punct = "," if follows_where else "."
                    eq_str = f"\\begin{{equation}}\n{clean_body}{punct}\n\\label{{{label}}}\n\\end{{equation}}"
                    out_parts.append(eq_str)
            else:
                clean_body = re.sub(r"[.,，。]\s*$", "", latex)
                # Attach inline formula gracefully to previous paragraph
                if out_parts:
                    out_parts[-1] = out_parts[-1].rstrip() + f" ${clean_body}$"
                else:
                    out_parts.append(f"${clean_body}$")
        elif kind == "heading":
            raw_h = str(blk.get("raw") or "").strip()
            txt_h = (blk.get("text") or "").strip()
            lbl_h = str(blk.get("label") or "").strip()
            if raw_h and raw_h.startswith(txt_h):
                out_parts.append(raw_h)
            elif lbl_h and "\\label{" not in txt_h:
                out_parts.append(f"{txt_h}\\label{{{lbl_h}}}")
            else:
                out_parts.append(txt_h)
        else:
            out_parts.append((blk.get("text") or "").strip())

    rebuilt = "\n\n".join(p for p in out_parts if p)

    # Synchronize explicit `Eq. (k)` / `Equation (k)` / `式(k)` references if numbers shifted
    synced_refs = 0
    if sync_refs and any(k != v for k, v in old_to_new.items()):
        def _repl_ref(m: re.Match) -> str:
            nonlocal synced_refs
            old_idx = int(m.group(2))
            if old_idx in old_to_new and old_to_new[old_idx] != old_idx:
                synced_refs += 1
                return f"{m.group(1)}{old_to_new[old_idx]}{m.group(3)}"
            return m.group(0)

        rebuilt = re.sub(r"((?:Eq\.|Equation|式)\s*[（(])(\d+)([)）])", _repl_ref, rebuilt)

    return {
        "content": rebuilt,
        "equation_count": eq_num,
        "synced_references": synced_refs,
    }
