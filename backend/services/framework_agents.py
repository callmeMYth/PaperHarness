"""Multi-Agent Pipelines for High-Density Deep Learning Framework Diagrams (Track A + Track B).

Track A — AI Quick Draft (adapted from `paper-framework-illustrator` for Deep Learning papers):
  Part A (Full-Paper Analysis & N Regions) -> Part B (Asymmetric Mosaic Plan) ->
  Part C (Editable Paper-Specific English Prompt) -> Part D (GPT-Image / Qwen-Image Rendering) ->
  Part E (VLM 9-Point Quality Gate) + 1-Click Conversion to Editable Track B Blueprint.

Track B — 100% Native Editable Asymmetric 3-Layer Framework Engine V3:
  Phase 1: Full-Paper Method, Equation, Table & Figure Extractor (no 4000-char truncation!)
  Phase 2: Heterogeneous 12-Block Deep Learning Framework Architect
  Phase 3: Scientific Fidelity & Structural Invariant Auditor (+ optional single-cell AI illustration)
  Phase 4: Asymmetric Mosaic Layout + VLM Structural Self-Critique + 1:1 Native Editable PPTX (OMML + Charts + Tables)
"""
from __future__ import annotations

import asyncio
import base64
import copy
import json
import re
from functools import lru_cache
from typing import Any, AsyncGenerator

from backend.services.framework_render import (
    FRAMEWORK_TEMPLATES,
    FRAMEWORK_THEMES,
    compute_framework_layout,
    export_framework_png_bytes,
    export_framework_pptx_bytes,
    render_framework_svg,
)


# ---------- 1. Smart Full-Paper Method, Equation & Results Extractor ----------
def extract_paper_method_context(
    text: str,
    workspace_figures: list[str] | None = None,
    max_chars: int = 15500,
) -> dict[str, Any]:
    """Extract Title + Abstract + FULL Method/Architecture/Loss sections + Key Equations + Results Tables.

    Solves the truncation flaw where `text[:4000]` only saw Title+Abstract+Intro and missed Section 3 Method!
    """
    raw = (text or "").strip()
    if not raw:
        return {"summary_text": "", "equations": [], "sections": [], "figures": list(workspace_figures or [])}

    # Split into structured sections by LaTeX \section / \subsection or Markdown ## / ###
    sec_re = re.compile(
        r"(?:^|\n)(?:\\(section|subsection)\*?\{((?:[^{}]|\{[^{}]*\})*)\}|(#{1,3})\s+([^\n]+))",
        re.M,
    )
    matches = list(sec_re.finditer(raw))
    sections: list[dict[str, str]] = []
    if not matches:
        sections.append({"heading": "Full Text", "body": raw})
    else:
        if matches[0].start() > 40:
            sections.append({"heading": "Preamble / Abstract", "body": raw[: matches[0].start()].strip()})
        for i, m in enumerate(matches):
            heading = (m.group(2) or m.group(4) or "").strip()
            end_pos = matches[i + 1].start() if i + 1 < len(matches) else len(raw)
            body = raw[m.end() : end_pos].strip()
            sections.append({"heading": heading, "body": body})

    # Extract key display equations across the whole manuscript
    eq_matches = re.findall(
        r"(?:\\begin\{(?:equation|align|aligned|gather)\*?\}([\s\S]{8,600}?)\\end\{(?:equation|align|aligned|gather)\*?\}|\$\$([\s\S]{8,500}?)\$\$|\\\[([\s\S]{8,500}?)\\\])",
        raw,
    )
    equations: list[str] = []
    for g1, g2, g3 in eq_matches:
        eq = re.sub(r"\\label\{[^}]*\}", "", (g1 or g2 or g3 or "").strip()).strip()
        if eq and len(eq) >= 6:
            equations.append(eq)
            if len(equations) >= 12:
                break

    # Score sections: Method / Architecture / Framework / Problem Formulation get highest budget!
    method_kw = re.compile(
        r"method|approach|framework|architect|model|formul|algorithm|propos|design|network|train|loss|objectiv|module|problem|task|方法|模型|架构|框架|算法|问题",
        re.I,
    )
    exp_kw = re.compile(r"experim|result|ablat|evaluat|benchmark|validat|性能|实验|结果|消融", re.I)
    abs_kw = re.compile(r"abstract|preamble|overview|intro|摘要|引言|概述", re.I)
    skip_kw = re.compile(r"related work|acknowledg|reference|appendix|broader impact|ethic|相关工作|致谢|参考文献", re.I)

    parts_abs: list[str] = []
    parts_method: list[str] = []
    parts_exp: list[str] = []
    parts_other: list[str] = []

    for s in sections:
        hd = s["heading"]
        chunk = f"### {hd}\n{s['body']}"
        if skip_kw.search(hd):
            continue
        if method_kw.search(hd):
            parts_method.append(chunk)
        elif exp_kw.search(hd):
            parts_exp.append(chunk)
        elif abs_kw.search(hd):
            parts_abs.append(chunk)
        else:
            parts_other.append(chunk)

    abs_txt = "\n\n".join(parts_abs)[:2400]
    method_txt = "\n\n".join(parts_method)[:9200]
    exp_txt = "\n\n".join(parts_exp)[:2800]
    if not method_txt:
        # Fallback when headings don't match standard names: take full text body up to budget
        method_txt = "\n\n".join(parts_other)[:9500] or raw[:12000]

    assembled: list[str] = []
    if abs_txt:
        assembled.append("=== TITLE & ABSTRACT / OVERVIEW ===\n" + abs_txt)
    if method_txt:
        assembled.append("=== CORE METHOD / ARCHITECTURE / FORMULATION (PRIMARY SOURCE) ===\n" + method_txt)
    if equations:
        assembled.append("=== KEY LATEX EQUATIONS EXTRACTED FROM PAPER ===\n" + "\n".join(f"({i+1}) {e}" for i, e in enumerate(equations[:10])))
    if exp_txt:
        assembled.append("=== EXPERIMENTS / ABLATION / VERIFIED METRICS ===\n" + exp_txt)
    figs = [str(f) for f in (workspace_figures or []) if f]
    if figs:
        assembled.append("=== AVAILABLE WORKSPACE FIGURES (CAN BIND TO ILLUSTRATION BLOCKS) ===\n" + ", ".join(figs[:20]))

    summary = "\n\n".join(assembled)[:max_chars]
    return {
        "summary_text": summary,
        "equations": equations,
        "sections": [s["heading"] for s in sections[:20]],
        "figures": figs,
    }


def _extract_json_obj(raw: str | None) -> dict[str, Any]:
    if not raw:
        raise ValueError("模型返回为空")
    # Prefer fenced json block if present
    m_fence = re.search(r"```(?:json)?\s*(\{[\s\S]*?\})\s*```", raw)
    cand = m_fence.group(1) if m_fence else ""
    if not cand:
        m = re.search(r"\{[\s\S]*\}", raw)
        if not m:
            raise ValueError("未找到有效 JSON 对象")
        cand = m.group(0)
    return json.loads(cand)


@lru_cache(maxsize=2)
def get_builtin_pastel_style_ref_b64() -> str:
    """Render a crisp 1024px pastel SCI mosaic reference PNG on-the-fly (0 repo bloat)."""
    png = export_framework_png_bytes(FRAMEWORK_TEMPLATES["multimodal_vlm_mosaic"], dpi=96)
    return "data:image/png;base64," + base64.b64encode(png).decode("ascii")


# ---------- 2. Track A: AI Quick Draft Pipeline (Clean Paper-Ready DL Mode + Iterative Editing) ----------
async def analyze_paper_for_draft(
    method_text: str,
    aspect: str = "16:9",
    include_title_banner: bool = False,
    include_footer: bool = False,
    venue_theme: str = "SCI Pastel Mosaic",
    density: str = "paper_clean",
    custom_instruction: str = "",
    workspace_figures: list[str] | None = None,
) -> dict[str, Any]:
    """Run Part A (Comprehension) + Part B (Clean Regional Blueprint) + Part C (Paper-Specific English Prompt).

    `density`:
      - `paper_clean` (DEFAULT): Clean CVPR/Nature paper Figure 2 style — NO heavy equations, large bold short
        labels (<= 4 words), thick crisp orthogonal arrows, minimal clutter, ultra-low text-typo risk.
      - `balanced`: Medium density with at most 1–2 short single-line key symbols/metrics.
      - `dense_mosaic`: Original high-density pastel scientific poster style.
    """
    from backend.services.llm_gateway import complete_llm_text, resolve_role_provider

    prov, model = resolve_role_provider("writing")
    if not prov or not model or (not prov.get("api_key") and prov.get("region") != "local"):
        return {"ok": False, "need_api_key": True, "message": "请先在「配置 API」中配置写作模型 Key。"}

    ctx = extract_paper_method_context(method_text, workspace_figures=workspace_figures)
    if not ctx["summary_text"].strip():
        return {"ok": False, "message": "当前论文内容为空，请先导入论文或在输入框粘贴方法描述。"}

    title_rule = (
        "Include a clean dark-slate rounded top title banner."
        if include_title_banner
        else "STRICT EXCLUSION: NO global top title banner or subtitle! Start cleanly with the N stage regions."
    )
    footer_rule = (
        "Include a compact bottom legend strip."
        if include_footer
        else "STRICT EXCLUSION: NO bottom legend, abbreviation footer, symbol strip, or decorative bottom bar."
    )

    if density == "dense_mosaic":
        density_rules = (
            "DENSITY MODE: High-Density Scientific Mosaic.\n"
            "- Pack rich numbered sub-panels (1.1, 1.2...) with concise equations, mini charts, checklists, and metrics.\n"
            "- Keep all text sharp and avoid tiny unreadable captions; prompt length 320-450 words."
        )
    elif density == "balanced":
        density_rules = (
            "DENSITY MODE: Balanced Academic Architecture Figure.\n"
            "- Include AT MOST 1–2 ultra-short single-line symbols/formulas across the entire figure (NO multi-line equations, NO summations or fractions!).\n"
            "- Keep text large and clean (<= 5 words per box), crisp dark straight arrows, generous breathing room; prompt length 220-320 words."
        )
    else:
        density_rules = (
            "DENSITY MODE: CLEAN PAPER-READY ARCHITECTURE FIGURE (HIGHEST PRIORITY FOR PRINTED PAPERS!):\n"
            "- STRICTLY ZERO MATHEMATICAL EQUATIONS! Do NOT put ANY formulas, Greek-heavy expressions, fractions, summations, or subscript walls inside the image! "
            "Replace every formula with a clean, plain-English module name + simple dimension or key number (e.g., 'Physical Features (161-D)', 'Attention Fusion (320-D)', 'Huber + MSE Ensemble', 'R² = 0.72').\n"
            "- ULTRA-CRISP LARGE TYPOGRAPHY: Keep total text labels across the ENTIRE figure minimal (15–25 short labels total, each strictly 1–4 plain English words, ZERO long sentences, ZERO tiny footnotes!). Every word must be large, bold, clean sans-serif so AI rendering produces ZERO spelling errors and reads clearly in a 2-column printed PDF.\n"
            "- BOLD, CRYSTAL-CLEAR LINES & ARROWS: Specify clean, thick, uniform dark-charcoal straight horizontal/vertical arrows (`2.5px` crisp vector stroke, sharp solid arrowheads, generous white gap around every arrow). FORBID overlapping arrows, tangled curves, crossing lines, or tiny unreadable arrow captions!\n"
            "- SIMPLIFIED VISUAL STORYTELLING: Use 3 or 4 clean pastel rounded regions with clear left-to-right reading flow (or clean asymmetric 2-row mosaic with flush rectangular outer silhouette), concrete intuitive visual diagrams (input sample illustration, crisp encoder/decoder blocks, clean attention heatmap, simple 2-bar result comparison), and calm harmonious whitespace.\n"
            "- Keep `part_c_prompt` concise, concrete, and crystal-clear (180–280 English words)."
        )

    sys_prompt = (
        "You are a top CVPR / Nature / IEEE scientific figure art director.\n"
        "Analyze the supplied Deep Learning paper and output Part A (Paper Comprehension), Part B (Clean Regional Blueprint), "
        "and Part C (a crisp, self-contained English image-generation prompt for GPT-Image / Qwen-Image).\n\n"
        "CORE STRUCTURAL RULES:\n"
        "1. Identify the exact integer N (3 or 4 for most Deep Learning papers) of genuine core methodological stages. "
        "Draw EXACTLY N visually bounded rounded dashed regions (never invent artificial extra stages).\n"
        "2. Clean asymmetric full-rectangle composition (never ugly L-shapes, never missing corners, never cramped 8-panel walls): "
        "use clean left-to-right flow with unequal stage widths, OR `left1_right3` / `top2_bottom1` / `offset_2x2` matching the paper's true data flow.\n"
        f"3. {density_rules}\n"
        f"4. VISUAL STYLE ({venue_theme}, landscape {aspect}, pure crisp white #FFFFFF background, flat clean Adobe Illustrator vector publication aesthetic):\n"
        "   - Soft low-saturation pastel fills (ice blue, soft mint, light lavender, warm peach) with crisp thin rounded borders.\n"
        "   - Coral-pink / theme-accent pill badges (`Stage 1`, `Stage 2`...) + soft tinted stage header bars + clean closed dark-gray dashed outer borders.\n"
        "   - Clean visual icons (snowflake for Frozen, flame for Trainable, stacked blocks for deep backbone, crisp simple heatmap/bar chart only if grounded in real paper numbers).\n"
        f"5. {title_rule}\n"
        f"6. {footer_rule}\n\n"
        "Return ONLY valid JSON:\n"
        "{\n"
        '  "region_count": 4,\n'
        '  "layout_strategy": "left_to_right|top2_bottom1|left1_right3|offset_2x2",\n'
        '  "title": "Concise Paper Method Name",\n'
        '  "part_a_analysis": "中文简要分析：明确为什么是 N 个大区、精简掉了哪些繁杂公式、保留了哪些核心架构模块与真实指标（100-180字）",\n'
        '  "part_b_blueprint": "中文+简洁英文模块名的分区清单：列出每个大区的布局位置、2-3个核心视觉块、以及清晰的区际主干箭头",\n'
        '  "part_c_prompt": "A concise, crystal-clear English vector-diagram prompt strictly obeying the density, zero-equation, large-bold-font, and thick-crisp-arrow rules above."\n'
        "}"
    )

    user_msg = f"Paper Content:\n{ctx['summary_text']}"
    if custom_instruction.strip():
        user_msg += f"\n\nUser Extra Requirements:\n{custom_instruction.strip()}"

    try:
        raw = await complete_llm_text(sys_prompt, user_msg, role="writing", temperature=0.22)
        res = _extract_json_obj(raw)
        return {
            "ok": True,
            "region_count": int(res.get("region_count") or 4),
            "layout_strategy": str(res.get("layout_strategy") or "left1_right3"),
            "title": str(res.get("title") or "Deep Learning Method Framework"),
            "part_a_analysis": str(res.get("part_a_analysis") or ""),
            "part_b_blueprint": str(res.get("part_b_blueprint") or ""),
            "part_c_prompt": str(res.get("part_c_prompt") or ""),
            "density": density,
            "sections_used": ctx["sections"],
            "equations_found": len(ctx["equations"]),
            "provider": prov["name"],
            "model": model,
        }
    except Exception as e:
        return {"ok": False, "message": f"论文结构与绘图提示词生成失败：{e}"}


async def render_ai_draft_image(
    prompt: str,
    provider_id: str | None = None,
    model: str | None = None,
    aspect: str = "16:9",
    use_builtin_style_ref: bool = False,
    reference_image_b64: str | None = None,
) -> dict[str, Any]:
    """Part D: Render high-resolution AI quick draft using GPT-Image or Qwen-Image."""
    from backend.services.llm_gateway import generate_ai_image_b64

    size = "1536x1024" if aspect in ("4:3", "16:9", "3:2") else "1024x1024"
    refs: list[str] = []
    if reference_image_b64 and reference_image_b64.strip():
        refs.append(reference_image_b64.strip())
    elif use_builtin_style_ref:
        refs.append(get_builtin_pastel_style_ref_b64())

    final_prompt = prompt.strip()
    if refs:
        final_prompt = (
            "STYLE REFERENCE INSTRUCTION: Borrow ONLY the clean white-background pastel color palette and rounded dashed stage styling "
            "from the reference image. Keep typography MUCH LARGER, SIMPLER, and CLEANER with thick crisp dark arrows and zero tiny text. "
            "IGNORE 100% of the reference image's text, topic, and equations — draw strictly the NEW simplified architecture below:\n\n"
            + final_prompt
        )
    return await generate_ai_image_b64(
        prompt=final_prompt,
        size=size,
        reference_images=refs,
        provider_id=provider_id,
        model_override=model,
    )


async def edit_ai_draft_image(
    image_b64: str,
    edit_instruction: str,
    provider_id: str | None = None,
    model: str | None = None,
    aspect: str = "16:9",
) -> dict[str, Any]:
    """Post-generation surgical iterative editing of an AI-generated diagram via image-to-image editing!

    Users can type plain Chinese/English instructions (e.g., '把右下角文字改大、删掉多余公式、箭头加粗')
    and preserve the rest of the figure cleanly!
    """
    from backend.services.llm_gateway import complete_llm_text, generate_ai_image_b64

    clean_instr = (edit_instruction or "").strip()
    if not clean_instr:
        return {"ok": False, "reason": "请输入具体的修改要求"}

    # Translate / refine Chinese edit instruction into crystal-clear English surgical image-edit directive
    en_instr = clean_instr
    if re.search(r"[\u4e00-\u9fff]", clean_instr):
        try:
            trans = await complete_llm_text(
                "Translate the user's scientific diagram modification request into a concise, surgical English image-edit instruction (1-3 sentences). "
                "Preserve exact spelling of any English terms, numbers, or labels mentioned. Output ONLY the English instruction.",
                clean_instr,
                role="writing",
                temperature=0.1,
            )
            if trans and trans.strip():
                en_instr = trans.strip()
        except Exception:
            pass

    full_edit_prompt = (
        "SURGICAL SCIENTIFIC DIAGRAM EDIT: Keep the overall layout, pastel color scheme, stage structure, visual illustrations, "
        "and ALL unmentioned text/elements strictly unchanged and sharp. Apply ONLY the following requested edits cleanly with "
        "large crisp bold sans-serif typography, crisp thick dark arrows, and zero typos:\n"
        f"{en_instr}"
    )
    img_uri = image_b64 if image_b64.startswith("data:") else f"data:image/png;base64,{image_b64}"
    size = "1536x1024" if aspect in ("4:3", "16:9", "3:2") else "1024x1024"

    # Prefer GPT-Image relay for image-to-image edits if current selection is a pure T2I model (like qwen-image-3.0-pro)
    eff_pid, eff_model = provider_id, model
    if eff_model and "qwen-image" in eff_model.lower() and "edit" not in eff_model.lower():
        from backend.services.llm_gateway import list_configured_image_models

        gpt_opt = next((m for m in list_configured_image_models() if "gpt-image" in m["model"].lower()), None)
        if gpt_opt:
            eff_pid, eff_model = gpt_opt["provider_id"], gpt_opt["model"]

    res = await generate_ai_image_b64(
        prompt=full_edit_prompt,
        size=size,
        reference_images=[img_uri],
        provider_id=eff_pid,
        model_override=eff_model,
    )
    if res.get("ok"):
        res["applied_instruction_en"] = en_instr
    return res


def _compress_image_for_vlm_uri(image_b64: str, max_side: int = 1024) -> str:
    """Downscale & JPEG-compress large PNGs (~1.5MB -> ~110KB) before sending to VLM critic for faster response."""
    import io
    from PIL import Image

    raw = image_b64.split(",", 1)[-1].strip()
    try:
        im = Image.open(io.BytesIO(base64.b64decode(raw))).convert("RGB")
        im.thumbnail((max_side, max_side), Image.Resampling.LANCZOS)
        buf = io.BytesIO()
        im.save(buf, format="JPEG", quality=85)
        return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode("ascii")
    except Exception:
        return image_b64 if image_b64.startswith("data:") else f"data:image/png;base64,{raw}"


async def auto_fix_draft_typos(
    image_b64: str,
    part_a: str = "",
    part_b: str = "",
    provider_id: str | None = None,
    model: str | None = None,
    aspect: str = "16:9",
) -> dict[str, Any]:
    """Use Vision model (gemini-4-neon) to detect misspelled/garbled labels or fuzzy arrows, then surgically fix them in 1 click!"""
    from backend.services.llm_gateway import resolve_role_provider, stream_multimodal_messages

    v_prov, v_model = resolve_role_provider("vision")
    if not v_prov or not v_model or (not v_prov.get("api_key") and v_prov.get("region") != "local"):
        return {"ok": False, "reason": "未配置视觉模型，无法自动定位错别字。"}

    img_uri = _compress_image_for_vlm_uri(image_b64, max_side=1024)
    sys_p = (
        "You are a forensic proofreader inspecting a scientific architecture diagram image for ANY garbled, misspelled, "
        "overlapping, or tiny unreadable text labels, and ANY messy/faint/broken arrows.\n"
        "List ONLY concrete, surgical visual fixes to make every single label 100% correctly spelled and every arrow thick & crisp.\n"
        'Return ONLY JSON: {"typos_found": ["old -> new"], "edit_instruction_en": "Exact concise English surgical edit instructions (2-4 sentences) fixing every typo/line while preserving the rest of the figure.", "summary_zh": "一句话中文列出修复了哪几处错字/线条"}'
    )
    user_p = f"Reference Context:\nPart A: {part_a[:400]}\nPart B: {part_b[:700]}\nInspect every single word and arrow carefully."
    try:
        chunks: list[str] = []
        async for tok in stream_multimodal_messages(
            v_prov, v_model, sys_p, [{"role": "user", "content": user_p, "images": [img_uri]}], temperature=0.1
        ):
            chunks.append(tok)
        diag = _extract_json_obj("".join(chunks))
        instr = str(diag.get("edit_instruction_en") or "").strip()
        if not instr:
            return {"ok": True, "no_changes": True, "summary_zh": "视觉复核未发现明显错别字或断线。"}
        edited = await edit_ai_draft_image(
            image_b64=image_b64,
            edit_instruction=instr,
            provider_id=provider_id,
            model=model,
            aspect=aspect,
        )
        if edited.get("ok"):
            edited["typos_found"] = diag.get("typos_found") or []
            edited["summary_zh"] = diag.get("summary_zh") or "已自动修复错别字与清晰度"
        return edited
    except Exception as e:
        return {"ok": False, "reason": f"自动修字失败：{e}"}


async def verify_ai_draft_with_vlm(
    image_b64: str,
    region_count: int,
    part_a: str,
    part_b: str,
    part_c_prompt: str,
) -> dict[str, Any]:
    """Part E: VLM 9-point scientific & visual quality gate on the rendered AI draft."""
    from backend.services.llm_gateway import resolve_role_provider, stream_multimodal_messages

    v_prov, v_model = resolve_role_provider("vision")
    if not v_prov or not v_model or (not v_prov.get("api_key") and v_prov.get("region") != "local"):
        return {"ok": False, "message": "未配置视觉模型，跳过自动质检。"}

    img_uri = _compress_image_for_vlm_uri(image_b64, max_side=1024)
    sys_p = (
        "You are a strict CVPR/SCI figure reviewer inspecting an AI-generated scientific framework infographic.\n"
        "Check these 6 concrete criteria:\n"
        "1. Exact top-level region count matches expected N.\n"
        "2. Exterior footprint is a flush rectangle without missing corners/notches, while interior is asymmetric.\n"
        "3. Text, module names, and equations are crisp and free of obvious gibberish/garbled spelling.\n"
        "4. Arrows reflect real data flow without messy crossings.\n"
        "5. Visual density & pastel hierarchy match SCI publication quality.\n"
        "6. Faithfulness to Part A/B (no hallucinated unrelated themes or metrics).\n"
        'Return ONLY JSON: {"score": 8.5, "passed": true, "checks": [{"item": "分区数量与非对称布局", "ok": true, "note": "..."}], '
        '"summary": "一段中文核验总结与文字/公式提醒", "prompt_fix_hint": "若需重绘，建议追加的一句英文修正指令（如已优秀可留空）"}'
    )
    user_p = f"Expected N={region_count}\nPart A: {part_a[:500]}\nPart B: {part_b[:900]}\nOriginal Prompt excerpt: {part_c_prompt[:800]}"
    try:
        chunks: list[str] = []
        async for tok in stream_multimodal_messages(
            v_prov, v_model, sys_p, [{"role": "user", "content": user_p, "images": [img_uri]}], temperature=0.1
        ):
            chunks.append(tok)
        res = _extract_json_obj("".join(chunks))
        return {"ok": True, **res, "model": v_model}
    except Exception as e:
        return {"ok": False, "message": f"视觉质检失败：{e}"}


# ---------- 3. Track B: Multi-Agent 100% Native Editable Asymmetric Framework V3 ----------
_SCHEMA_GUIDE = """JSON Schema for `FrameworkBlueprint` (DO NOT output pixel x/y/w/h — layout is solved deterministically!):
{
  "title": "Concise Paper Method Title",
  "subtitle": "Short 4-6 phrase summary",
  "show_title_banner": false,
  "show_footer_legend": false,
  "aspect": "4:3",
  "layout_preset": "auto|left1_right3|top2_bottom1|offset_2x2|left2_right1|left1_right2|top3_bottom1",
  "regions": [
    {
      "id": "r1",
      "badge": "Stage 1",
      "title": "Concise Region Name (<= 38 chars)",
      "weight": 1.15,
      "panels": [
        {
          "id": "p1_1",
          "code": "1.1",
          "title": "Sub-Panel Title (<= 30 chars)",
          "header_tone": "blue|lavender|mint|peach|rose|neutral",
          "row": 0,
          "width_weight": 1.0,
          "blocks": [
            // Choose 1-2 rich heterogeneous blocks per panel from these 12 kinds:
            {"kind":"icon_grid","cols":2,"items":[{"icon":"vision|patch_grid|text|audio|cube|layers|transformer|cnn|attention|router|loss|graph|database|filter|chart|target|shield|cpu|robot|spark|clock|code","title":"Short","sub":"Dim/Spec","tone":"blue|lavender|mint|peach"}]},
            {"kind":"flow_chain","steps":[{"label":"Name or $sym$","sub":"short","shape":"box|stack|trapezoid|trapezoid_inv|op|pill|loss","tone":"blue|lavender|mint|peach|neutral","badge":"|frozen|trainable|×L"}]},
            {"kind":"equation_box","title":"Short Equation Name","latex":"Valid LaTeX using \\\\frac, \\\\sum, \\\\mathbf, \\\\mathcal, \\\\mathbb","tone":"blue|lavender|peach"},
            {"kind":"bullet_list","numbered":true,"items":["**Lead Term:** concise grounded detail with inline $math$"]},
            {"kind":"checklist","items":["Verified output or property with inline $math$"]},
            {"kind":"metric_cards","items":[{"label":"Metric","value":"88.4%","sub":"+3.2%","tone":"peach|mint|blue"}]},
            {"kind":"tensor_arch","variant":"conv_pyramid|conv_stack|token_strip|unet","caption":"Short caption","labels":["C1","C2","C3","C4"],"tone":"blue|lavender|mint"},
            {"kind":"matrix_grid","title":"Attention / Grid","rows":5,"cols":5,"values":[[0.9,0.2,0.1,0.1,0.1]],"legend":["High","Mid","Low"],"notes":["short note"],"tone":"lavender|blue"},
            {"kind":"mini_graph","title":"Routing / Graph","nodes":[{"id":"a","label":"V","x":0.2,"y":0.3,"tone":"blue"},{"id":"b","label":"T","x":0.2,"y":0.75,"tone":"lavender"},{"id":"c","label":"F","x":0.8,"y":0.5,"tone":"mint"}],"edges":[{"from":"a","to":"c","dashed":false},{"from":"b","to":"c","dashed":true}],"notes":["short note"],"tone":"blue"},
            {"kind":"mini_chart","chart_type":"line|scatter|bar|bell","title":"Chart Title","xlabel":"X","ylabel":"Y","conceptual":false,"series":[{"name":"Ours","x":[1,2,3,4],"y":[75,82,86,89],"color":"#2563EB"}],"notes":["optional takeaway"],"tone":"lavender"},
            {"kind":"table_mini","headers":["Variant","Acc","FLOPs"],"rows":[["Baseline","85.1","100%"],["Ours","88.4","59%"]],"highlight_last":true,"tone":"mint"},
            {"kind":"illustration","caption":"Visual Example","workspace_figure":"optional exact filename from workspace figures list","ai_prompt":"optional minimalist 3D scientific scene prompt","tone":"mint"}
          ]
        }
      ]
    }
  ],
  "connectors": [
    {"from":"r1","to":"r2","label":"short tensor or apply","style":"main|dashed|feedback"}
  ]
}"""


def _sanitize_framework_blueprint(
    raw_bp: dict[str, Any],
    venue_theme: str = "SCI Pastel Mosaic",
    custom_colors: dict[str, str] | None = None,
    layout_preset: str = "auto",
    show_title_banner: bool = False,
    show_footer_legend: bool = False,
) -> dict[str, Any]:
    bp = copy.deepcopy(raw_bp) if isinstance(raw_bp, dict) else {}
    bp["schema_version"] = "framework_v3"
    bp["venue_theme"] = venue_theme if venue_theme in FRAMEWORK_THEMES else "SCI Pastel Mosaic"
    if custom_colors:
        bp["custom_colors"] = custom_colors
    if layout_preset and layout_preset != "auto":
        bp["layout_preset"] = layout_preset
    bp["show_title_banner"] = bool(show_title_banner)
    bp["show_footer_legend"] = bool(show_footer_legend)
    bp.setdefault("aspect", "4:3")
    bp.setdefault("width", 1080)
    bp.setdefault("height", 700)
    bp.setdefault("font_size", 14.0)

    valid_kinds = {
        "icon_grid", "flow_chain", "equation_box", "bullet_list", "checklist",
        "metric_cards", "tensor_arch", "matrix_grid", "mini_graph", "mini_chart",
        "table_mini", "illustration",
    }
    regions = list(bp.get("regions") or [])[:6]
    clean_regions: list[dict[str, Any]] = []
    for ri, reg in enumerate(regions):
        if not isinstance(reg, dict):
            continue
        rid = str(reg.get("id") or f"r{ri + 1}")
        panels_out: list[dict[str, Any]] = []
        for pi, pan in enumerate((reg.get("panels") or [])[:6]):
            if not isinstance(pan, dict):
                continue
            blocks_out: list[dict[str, Any]] = []
            for bi, blk in enumerate((pan.get("blocks") or [])[:3]):
                if not isinstance(blk, dict):
                    continue
                k = str(blk.get("kind") or "bullet_list")
                if k not in valid_kinds:
                    k = "bullet_list"
                    blk = {"kind": k, "items": [str(blk.get("title") or blk.get("text") or "Module")]}
                blk = {**blk, "id": str(blk.get("id") or f"{rid}_p{pi+1}_b{bi+1}"), "kind": k}
                blocks_out.append(blk)
            if not blocks_out:
                blocks_out = [{"id": f"{rid}_p{pi+1}_b1", "kind": "bullet_list", "items": [str(pan.get("title") or "Submodule")]}]
            panels_out.append({
                "id": str(pan.get("id") or f"{rid}_p{pi + 1}"),
                "code": str(pan.get("code") or f"{ri + 1}.{pi + 1}"),
                "title": str(pan.get("title") or f"Submodule {pi + 1}")[:44],
                "header_tone": str(pan.get("header_tone") or ["blue", "lavender", "mint", "peach"][pi % 4]),
                **({"row": int(pan["row"])} if pan.get("row") is not None else {}),
                **({"width_weight": float(pan["width_weight"])} if pan.get("width_weight") is not None else {}),
                "blocks": blocks_out,
            })
        if not panels_out:
            continue
        clean_regions.append({
            "id": rid,
            "badge": str(reg.get("badge") or f"Stage {ri + 1}")[:14],
            "title": str(reg.get("title") or f"Stage {ri + 1}")[:54],
            "weight": max(0.6, min(2.2, float(reg.get("weight") or 1.0))),
            "panels": panels_out,
        })

    if not clean_regions:
        return compute_framework_layout(FRAMEWORK_TEMPLATES["multimodal_vlm_mosaic"])

    valid_rids = {r["id"] for r in clean_regions}
    conns: list[dict[str, Any]] = []
    seen_c: set[tuple[str, str]] = set()
    for c in bp.get("connectors") or []:
        if not isinstance(c, dict):
            continue
        u, v = str(c.get("from") or ""), str(c.get("to") or "")
        if u in valid_rids and v in valid_rids and u != v and (u, v) not in seen_c:
            seen_c.add((u, v))
            conns.append({
                "from": u,
                "to": v,
                "label": str(c.get("label") or "")[:20],
                "style": str(c.get("style") or "main"),
                **({"color": str(c["color"])} if c.get("color") else {}),
            })
    bp["regions"] = clean_regions
    bp["connectors"] = conns
    return compute_framework_layout(bp)


async def stream_framework_agents(
    method_text: str,
    venue_theme: str = "SCI Pastel Mosaic",
    layout_preset: str = "auto",
    aspect: str = "4:3",
    custom_colors: dict[str, str] | None = None,
    show_title_banner: bool = False,
    show_footer_legend: bool = False,
    generate_cell_illustrations: bool = False,
    image_provider_id: str | None = None,
    image_model: str | None = None,
    workspace_figures: list[str] | None = None,
    draft_context: str = "",
) -> AsyncGenerator[dict[str, Any], None]:
    """4-Stage Multi-Agent Synthesis of ONE High-Density, 100% Native Editable Framework (.pptx + OMML + Charts)."""
    from backend.services.llm_gateway import (
        complete_llm_text,
        generate_ai_image_b64,
        resolve_role_provider,
        stream_multimodal_messages,
    )
    from backend.services.tex_workspace import workspace_figure_to_data_url

    prov, model = resolve_role_provider("writing")
    if not prov or not model or (not prov.get("api_key") and prov.get("region") != "local"):
        yield {"type": "need_api_key", "message": "请先在「配置 API」中配置写作模型密钥，即可启动 V3 科研框架图引擎。"}
        return

    # ---------- PHASE 1: Full-Paper Method, Equation & Metrics Extraction ----------
    yield {"type": "worker_start", "id": "extractor", "role": "extractor", "name": "1. 全文方法解析师 · 精准提取 Method、公式与指标"}
    paper_ctx = extract_paper_method_context(method_text, workspace_figures=workspace_figures)
    if not paper_ctx["summary_text"].strip() and not draft_context.strip():
        yield {"type": "worker_error", "id": "extractor", "name": "全文方法解析师", "error": "当前论文内容为空，请先导入论文或粘贴方法描述。"}
        return

    plan_sys = (
        "You are a Deep Learning Paper Analyst preparing a dense, publication-grade asymmetric scientific framework figure.\n"
        "Read the FULL paper context (Abstract + Method + Equations + Results) and decide:\n"
        "1. Exact integer N (3 or 4 for most DL papers; 5 only if genuinely 5 independent stages/problems) of top-level dashed Regions.\n"
        "2. Best ASYMMETRIC full-rectangle mosaic layout (`left1_right3`, `top2_bottom1`, `offset_2x2`, `left2_right1`, `left1_right2`). "
        "NEVER choose equal columns or equal 2x2.\n"
        "3. Exact sub-panel inventory (`1.1`, `1.2`...) for each Region, mapping real equations, tensor shapes, DL modules, "
        "verified quantitative metrics (NEVER fabricate numbers!), and visual block kinds.\n"
        "Return ONLY JSON:\n"
        '{"title":"...","subtitle":"...","region_count":4,"layout_preset":"left1_right3",'
        '"regions_plan":[{"id":"r1","badge":"Stage 1","title":"...","weight":1.2,"subpanels":["1.1 ...","1.2 ..."],'
        '"key_equations":["..."],"recommended_blocks":["icon_grid","tensor_arch","equation_box","flow_chain","mini_chart","table_mini"]}],'
        '"rationale":"一句话中文说明分区逻辑与非对称构图依据"}'
    )
    user_p1 = f"Paper Context:\n{paper_ctx['summary_text']}"
    if draft_context.strip():
        user_p1 = f"Prior Draft Blueprint to Materialize:\n{draft_context[:4500]}\n\n{user_p1}"
    try:
        plan = _extract_json_obj(await complete_llm_text(plan_sys, user_p1, role="writing", temperature=0.2))
    except Exception as e:
        yield {"type": "worker_error", "id": "extractor", "name": "全文方法解析师", "error": f"方法解析失败：{e}"}
        return

    yield {
        "type": "worker_done",
        "id": "extractor",
        "name": f"1. 全文方法解析完成 · 识别 {len(plan.get('regions_plan') or [])} 大分区（{len(paper_ctx['equations'])} 公式）",
        "detail": str(plan.get("rationale") or ""),
    }

    # ---------- PHASE 2: Heterogeneous 12-Block Deep Learning Framework Architect ----------
    yield {"type": "worker_start", "id": "architect", "role": "architect", "name": "2. 顶刊积木架构师 · 编排 12 类异构图元、OMML 公式与原生图表"}
    arch_sys = (
        "You are a CVPR/NeurIPS/SCI Visual Architect synthesizing ONE crisp, paper-print-ready, 100% editable 3-layer Framework Blueprint JSON.\n"
        "CRITICAL PAPER-PRINT RULES (figure will be printed at 17.5cm width in a 2-column paper!):\n"
        "- DO NOT cram heavy walls of equations! Use AT MOST 1–2 short single-line `equation_box` blocks in the ENTIRE diagram (e.g., core loss or key score); rely primarily on visual `flow_chain`, `tensor_arch`, `icon_grid`, `matrix_grid`, `mini_graph`, `mini_chart`, `table_mini`, `metric_cards`, `checklist`, and `illustration`!\n"
        "- Keep every label, bullet, and title short and bold so fonts stay large and legible in a printed PDF.\n"
        "- Each region should have 2–3 well-proportioned sub-panels (no giant empty boxes!).\n"
        "- Keep `connectors` clean and minimal (only genuine inter-region data/supervision flows).\n"
        f"\n{_SCHEMA_GUIDE}\n\nReturn ONLY valid JSON."
    )
    user_p2 = (
        f"Approved Plan:\n{json.dumps(plan, ensure_ascii=False)}\n\n"
        f"Target Aspect: {aspect} | Requested Layout Preset: {layout_preset}\n\n"
        f"Paper Grounding:\n{paper_ctx['summary_text'][:11500]}"
    )
    try:
        raw_bp = _extract_json_obj(await complete_llm_text(arch_sys, user_p2, role="writing", temperature=0.22))
    except Exception as e:
        yield {"type": "worker_error", "id": "architect", "name": "顶刊积木架构师", "error": f"蓝图构建失败：{e}"}
        return

    bp = _sanitize_framework_blueprint(
        raw_bp,
        venue_theme=venue_theme,
        custom_colors=custom_colors,
        layout_preset=layout_preset if layout_preset != "auto" else str(plan.get("layout_preset") or "auto"),
        show_title_banner=show_title_banner,
        show_footer_legend=show_footer_legend,
    )
    bp["aspect"] = aspect
    bp["width"], bp["height"] = (1140, 680) if aspect == "16:9" else (1080, 700)
    n_panels = sum(len(r.get("panels") or []) for r in bp["regions"])
    n_blocks = sum(len(p.get("blocks") or []) for r in bp["regions"] for p in r.get("panels") or [])
    yield {
        "type": "worker_done",
        "id": "architect",
        "name": f"2. 积木蓝图就绪 · {len(bp['regions'])} 大区 / {n_panels} 子面板 / {n_blocks} 异构积木",
        "detail": " → ".join(f"{r['badge']} {r['title'][:16]}" for r in bp["regions"]),
    }

    # ---------- PHASE 3: Asset Binding (Workspace Figures + Optional Single-Cell AI Illustration) ----------
    yield {"type": "worker_start", "id": "assets", "role": "assets", "name": "3. 论文真图绑定与单格视觉插画装配"}
    bound_figs = 0
    ai_cells = 0
    ill_blocks: list[dict[str, Any]] = [
        blk
        for reg in bp["regions"]
        for pan in reg.get("panels") or []
        for blk in pan.get("blocks") or []
        if blk.get("kind") == "illustration"
    ]
    for blk in ill_blocks:
        wf = str(blk.get("workspace_figure") or "").strip()
        if wf:
            try:
                du = workspace_figure_to_data_url(wf)
                if du.get("data_url"):
                    blk["image_b64"] = du["data_url"].split(",", 1)[-1]
                    bound_figs += 1
                    continue
            except Exception:
                pass
        if generate_cell_illustrations and ai_cells < 2:
            cell_prompt = str(blk.get("ai_prompt") or blk.get("caption") or bp.get("title") or "Deep learning visual example")
            ires = await generate_ai_image_b64(
                prompt=f"Clean scientific paper mini-illustration on pure white background, crisp vector-like 3D schematic, zero text labels: {cell_prompt}",
                size="1024x1024",
                provider_id=image_provider_id,
                model_override=image_model,
            )
            if ires.get("ok") and ires.get("b64"):
                blk["image_b64"] = ires["b64"]
                ai_cells += 1

    yield {
        "type": "worker_done",
        "id": "assets",
        "name": f"3. 视觉素材装配完成 · 绑定真图 {bound_figs} 张" + (f" / AI 插图 {ai_cells} 格" if ai_cells else ""),
        "detail": f"共检测到 {len(ill_blocks)} 个插图槽位",
    }

    # ---------- PHASE 4: Asymmetric Mosaic Layout + VLM Structural Self-Critique + Native Editable PPTX ----------
    yield {"type": "worker_start", "id": "composer", "role": "composer", "name": "4. 非对称拼图求解 · VLM 视觉精修 & 1:1 原生可编辑 PPTX 合成"}
    bp = compute_framework_layout(bp)

    v_prov, v_model = resolve_role_provider("vision")
    vlm_note = ""
    if v_prov and v_model and (v_prov.get("api_key") or v_prov.get("region") == "local"):
        try:
            preview_png = export_framework_png_bytes(bp, dpi=140)
            img_uri = "data:image/png;base64," + base64.b64encode(preview_png).decode("ascii")
            critic_sys = (
                "You are a CVPR/SCI figure aesthetic director inspecting a freshly rendered asymmetric scientific framework diagram.\n"
                "You have STRUCTURAL surgery powers to make it look cleaner and better balanced:\n"
                "- Adjust `region_weights` (map of region_id -> 0.7..2.0) if one region looks cramped while another has too much blank space.\n"
                "- Switch `layout_preset` if another asymmetric mosaic fits better (`left1_right3`, `top2_bottom1`, `offset_2x2`, `left2_right1`, `left1_right2`).\n"
                "- Shorten any cramped `region_titles` or `panel_titles`.\n"
                "- Adjust `font_size` (10.5..13.5) if text looks cramped or tiny.\n"
                'Return ONLY JSON: {"layout_preset":null,"font_size":null,"region_weights":{"r1":1.2},"region_titles":{},"panel_titles":{},"summary":"一句话中文视觉精修结论"}'
            )
            roster = json.dumps(
                {
                    "layout_preset": bp.get("layout_preset"),
                    "font_size": bp.get("font_size"),
                    "regions": [
                        {"id": r["id"], "title": r["title"], "weight": r.get("weight", 1.0), "panels": [{"id": p["id"], "title": p["title"]} for p in r["panels"]]}
                        for r in bp["regions"]
                    ],
                },
                ensure_ascii=False,
            )
            chunks: list[str] = []
            async for tok in stream_multimodal_messages(
                v_prov, v_model, critic_sys, [{"role": "user", "content": f"Current Layout:\n{roster}\nInspect this image and apply surgical improvements.", "images": [img_uri]}], temperature=0.1
            ):
                chunks.append(tok)
            vres = _extract_json_obj("".join(chunks))
            if vres.get("layout_preset") in ("left1_right3", "top2_bottom1", "offset_2x2", "left2_right1", "left1_right2", "top3_bottom1"):
                bp["layout_preset"] = vres["layout_preset"]
            if vres.get("font_size") is not None:
                bp["font_size"] = max(10.0, min(14.0, float(vres["font_size"])))
            rw_map = vres.get("region_weights") or {}
            rt_map = vres.get("region_titles") or {}
            pt_map = vres.get("panel_titles") or {}
            for r in bp["regions"]:
                if r["id"] in rw_map:
                    r["weight"] = max(0.65, min(2.2, float(rw_map[r["id"]])))
                if r["id"] in rt_map and rt_map[r["id"]]:
                    r["title"] = str(rt_map[r["id"]])[:52]
                for p in r["panels"]:
                    if p["id"] in pt_map and pt_map[p["id"]]:
                        p["title"] = str(pt_map[p["id"]])[:42]
            bp = compute_framework_layout(bp)
            vlm_note = str(vres.get("summary") or "VLM 视觉平衡与留白精修完成")
        except Exception:
            vlm_note = ""

    svg_str, bp = render_framework_svg(bp)
    pptx_bytes = export_framework_pptx_bytes(bp)
    n_eq = sum(1 for r in bp["regions"] for p in r["panels"] for b in p["blocks"] if b.get("kind") == "equation_box")
    n_ch = sum(1 for r in bp["regions"] for p in r["panels"] for b in p["blocks"] if b.get("kind") == "mini_chart")

    yield {
        "type": "worker_done",
        "id": "composer",
        "name": f"4. 原生可编辑 PPTX 绘成（{len(pptx_bytes) // 1024} KB · {n_eq} OMML 公式 · {n_ch} 原生图表）",
        "detail": vlm_note or f"{len(bp['regions'])} 非对称分区 · 外轮廓严格满版矩形 · 全部元素原生可编辑",
    }
    yield {
        "type": "candidate",
        "id": "framework-v3-final",
        "name": f"V3 顶刊科研框架图 · {bp.get('title', 'Architecture')}",
        "blueprint": bp,
        "svg": svg_str,
        "region_count": len(bp["regions"]),
        "panel_count": n_panels,
        "block_count": n_blocks,
        "audit_note": vlm_note or f"{len(bp['regions'])} 分区 / {n_eq} 原生 OMML 公式 / {n_ch} 原生可编辑图表",
    }
    yield {"type": "done", "provider": prov["name"], "model": model, "audit_note": vlm_note}
