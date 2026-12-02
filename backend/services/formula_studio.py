"""Interactive Formula Composer, Placement Recommender & Symbol Consistency Engine.

Gives authors BOTH:
1. AI/heuristic Recommended Placement Anchors between/inside paragraphs (Display vs Inline, with rationale).
2. Full Manual Placement Control (move equation up/down across paragraphs, switch Inline <-> Display,
   edit LaTeX, and automatically synchronize contextual equation references `Eq. (k)` and trailing punctuation).
3. Paper-wide Symbol Consistency Audit (flags conflicting styles like `x` vs `\\mathbf{x}` and generates a Notation Table).
"""
from __future__ import annotations

import re
from collections import defaultdict
from typing import Any

EQ_BLOCK_RE = re.compile(
    r"(\\begin\{(equation|align|gather|multline)\*?\}([\s\S]*?)\\end\{\2\*?\}|\\\[([\s\S]*?)\\\]|\$\$([\s\S]*?)\$\$)",
    re.S,
)
INLINE_MATH_RE = re.compile(r"(?<!\$)\$([^$\n]{1,160})\$(?!\$)")
_LATEX_ENV_PROTECT_RE = re.compile(
    r"\\begin\{(figure\*?|table\*?|abstract|itemize|enumerate|algorithm\*?)\}[\s\S]*?\\end\{\1\}",
    re.S,
)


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

    for raw in restored_blocks:
        # Headings (LaTeX or Markdown, optionally with attached \label{...})
        m_tex_h = re.match(r"^(\\(?:sub)*section\*?\{(?:[^{}]|\{[^{}]*\})*\})(?:\s*\\label\{([^}]+)\})?$", raw)
        if m_tex_h:
            blocks.append({
                "id": f"blk-{len(blocks)}",
                "kind": "heading",
                "text": m_tex_h.group(1),
                "label": m_tex_h.group(2) or "",
                "raw": raw,
            })
            continue
        if re.match(r"^#{1,4}\s+[^\n]+$", raw):
            blocks.append({"id": f"blk-{len(blocks)}", "kind": "heading", "text": raw, "raw": raw})
            continue

        # Keep figure / table / abstract / list blocks intact without breaking equations inside captions
        if re.match(r"^\\begin\{(?:figure\*?|table\*?|abstract|itemize|enumerate|algorithm\*?)\}", raw):
            blocks.append({"id": f"blk-{len(blocks)}", "kind": "paragraph", "text": raw})
            continue

        # Check if display equations are embedded inside a paragraph
        eq_matches = list(EQ_BLOCK_RE.finditer(raw))
        if not eq_matches:
            blocks.append({"id": f"blk-{len(blocks)}", "kind": "paragraph", "text": raw})
            continue

        pos = 0
        for m in eq_matches:
            before = raw[pos : m.start()].strip()
            if before:
                blocks.append({"id": f"blk-{len(blocks)}", "kind": "paragraph", "text": before})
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
                "latex": clean_latex,
                "orig_latex": clean_latex,
                "orig_env": orig_env,
                "wrapped_aligned": wrapped_aligned,
                "raw": full_tok,
            })
            pos = m.end()
        after = raw[pos:].strip()
        if after:
            blocks.append({"id": f"blk-{len(blocks)}", "kind": "paragraph", "text": after})

    return blocks


def analyze_formulas_and_placements(text: str) -> dict[str, Any]:
    """Extract equations, audit notation consistency, and recommend optimal insertion anchors."""
    blocks = split_paragraphs_preserving_blocks(text)
    equations = [b for b in blocks if b["kind"] == "equation"]

    # Symbol extraction & consistency audit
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
            symbol_conflicts.append({
                "symbol": base,
                "variants": sorted(forms),
                "suggestion": f"Verify whether scalar `{base}` and vector/matrix `{next(f for f in forms if 'mathbf' in f)}` refer to distinct quantities; keep notation consistent.",
            })

    # Recommend optimal insertion anchors for new equations
    recommendations: list[dict[str, Any]] = []
    trigger_re = re.compile(
        r"\b(formulate|objective|loss|optimization|saliency|probability|score|similarity|attention|distance|weighted|budget-constrained|define)\b",
        re.I,
    )
    for idx, blk in enumerate(blocks):
        if blk["kind"] != "paragraph":
            continue
        next_is_eq = idx + 1 < len(blocks) and blocks[idx + 1]["kind"] == "equation"
        if next_is_eq:
            continue
        hits = trigger_re.findall(blk["text"])
        if hits:
            kw = hits[0].lower()
            suggested_latex = (
                r"\mathcal{L}_{\text{total}} = \mathcal{L}_{\text{task}} + \lambda \left(\frac{|\mathcal{R}|}{N} - \rho\right)^2"
                if kw in ("formulate", "objective", "loss", "optimization", "budget-constrained")
                else r"\mathrm{Score}(\mathbf{x}_i, \mathbf{q}) = \frac{\mathbf{x}_i^\top \mathbf{q}}{\|\mathbf{x}_i\|_2 \|\mathbf{q}\|_2}"
            )
            recommendations.append({
                "id": f"rec-{idx}",
                "after_block_index": idx,
                "recommended_mode": "display",
                "trigger": kw,
                "rationale": f"Paragraph introduces `{kw}` without an explicit formal expression — inserting a numbered display equation immediately after clarifies mathematical rigor.",
                "suggested_latex": suggested_latex,
                "suggested_label": f"eq:{kw}",
                "suggested_where": r"where $\lambda > 0$ balances task fidelity against the target token budget ratio $\rho$.",
            })

    return {
        "blocks": blocks,
        "equations": equations,
        "symbol_conflicts": symbol_conflicts,
        "recommendations": recommendations[:5],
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
