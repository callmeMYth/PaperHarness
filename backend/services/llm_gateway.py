"""Lean Multi-Provider LLM Gateway & Academic Agent Harness.

- Live `/models` discovery using user's API key (zero stale hardcoded model lists).
- Native Anthropic `/v1/messages` + smart Claude 3rd-party relay adapter (auto-handles
  both `x-api-key` and `Authorization: Bearer` headers and `/v1` path normalization).
- OpenAI-compatible protocol covering domestic presets, international presets, local
  Ollama/vLLM, and One-API/New-API relays.
"""
from __future__ import annotations

import asyncio
import base64
import json
import re
import time
from typing import Any, AsyncGenerator

import httpx

from backend.config import load_settings
from backend.services.academic_engine import (
    extract_glossary,
    load_skill_context,
    retrieve_native_examples,
)
from backend.services.corpus_trainer import get_active_custom_style_guidance
from backend.services.terminology_and_search import (
    check_translation_consistency,
    match_glossary_in_text,
)


def _normalize_base(url: str) -> str:
    u = url.strip().rstrip("/")
    u = re.sub(r"/(chat/completions|messages|models)$", "", u)
    return u


def _anthropic_headers_variants(api_key: str, protocol: str) -> list[dict[str, str]]:
    """Build auth header candidates: Anthropic official uses x-api-key; 3rd-party Claude relays may expect x-api-key, Bearer, or both."""
    base = {"anthropic-version": "2023-06-01", "content-type": "application/json"}
    if protocol == "anthropic_relay":
        return [
            {**base, "x-api-key": api_key, "Authorization": f"Bearer {api_key}"},
            {**base, "x-api-key": api_key},
            {**base, "Authorization": f"Bearer {api_key}"},
        ]
    return [{**base, "x-api-key": api_key}]


def _candidate_endpoint(base_url: str, suffix: str) -> list[str]:
    """Always prefer `/v1<suffix>` first when base_url lacks a version segment (prevents hitting SPA HTML pages at `/messages`)."""
    b = _normalize_base(base_url)
    if not b.endswith("/v1") and not re.search(r"/v\d+$", b):
        return [f"{b}/v1{suffix}", f"{b}{suffix}"]
    return [f"{b}{suffix}"]


def resolve_role_provider(
    role: str = "writing",
    provider_id: str | None = None,
    model: str | None = None,
) -> tuple[dict[str, Any] | None, str]:
    cfg = load_settings()
    providers = {p["id"]: p for p in cfg.get("providers", [])}
    route = cfg.get("routing", {}).get(role, {})
    pid = provider_id or route.get("provider_id")
    prov = providers.get(pid) if pid else None

    if prov and not prov.get("api_key") and prov.get("region") != "local":
        for p in cfg.get("providers", []):
            if p.get("api_key") and p.get("region") != "local":
                prov = p
                model = model or p.get("default_model") or (p.get("models") or [""])[0]
                break

    if not prov:
        return None, model or ""
    chosen_model = model or route.get("model") or prov.get("default_model") or (prov.get("models") or [""])[0]
    return prov, chosen_model


async def fetch_provider_models(base_url: str, api_key: str, protocol: str = "openai") -> dict[str, Any]:
    """Query the provider's live `/models` endpoint using the supplied API key."""
    t0 = time.perf_counter()
    if not base_url.strip():
        return {"ok": False, "latency_ms": 0, "error": "请先填写 Base URL", "models": []}

    endpoints = _candidate_endpoint(base_url, "/models")
    header_sets = (
        _anthropic_headers_variants(api_key, protocol)
        if protocol in ("anthropic", "anthropic_relay")
        else ([{"Authorization": f"Bearer {api_key}"}] if api_key else [{}])
    )

    last_err = "无法连接到接口"
    try:
        async with httpx.AsyncClient(timeout=14.0, follow_redirects=True) as client:
            for ep in endpoints:
                for hdrs in header_sets:
                    try:
                        r = await client.get(ep, headers=hdrs)
                        ms = int((time.perf_counter() - t0) * 1000)
                        if r.status_code == 200:
                            ctype = (r.headers.get("content-type") or "").lower()
                            if "text/html" in ctype or r.text.lstrip().startswith("<"):
                                last_err = f"接口返回了网页 HTML ({ep})，请检查 Base URL"
                                continue
                            data = r.json()
                            raw = data.get("data") or data.get("models") or (data if isinstance(data, list) else [])
                            models = sorted({m["id"] if isinstance(m, dict) and "id" in m else str(m) for m in raw if m})
                            return {"ok": True, "latency_ms": ms, "models": models[:200], "count": len(models)}
                        last_err = f"HTTP {r.status_code}: {r.text[:180]}"
                        if r.status_code in (401, 403):
                            continue  # Try alternate auth header on 3rd-party relays
                    except Exception as e:
                        last_err = str(e)
    except Exception as e:
        last_err = str(e)

    return {"ok": False, "latency_ms": int((time.perf_counter() - t0) * 1000), "error": last_err, "models": []}


def _split_data_url(uri: str) -> tuple[str, str]:
    m = re.match(r"^data:(image/[a-zA-Z0-9.+-]+);base64,(.+)$", uri.strip(), re.S)
    if m:
        return m.group(1), m.group(2)
    return "image/png", uri.split(",")[-1].strip()


def _format_messages_openai(system_prompt: str, messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = [{"role": "system", "content": system_prompt}]
    for msg in messages:
        role = msg.get("role", "user")
        text = str(msg.get("content") or "")
        images = msg.get("images") or []
        if images and role == "user":
            blocks: list[dict[str, Any]] = [{"type": "text", "text": text or "请查看这张图片"}]
            for img in images:
                url = img if str(img).startswith("data:") or str(img).startswith("http") else f"data:image/png;base64,{img}"
                blocks.append({"type": "image_url", "image_url": {"url": url}})
            out.append({"role": role, "content": blocks})
        else:
            out.append({"role": role, "content": text})
    return out


def _format_messages_anthropic(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Format messages using official Anthropic Messages API content-block arrays."""
    out: list[dict[str, Any]] = []
    for msg in messages:
        role = msg.get("role", "user")
        if role not in ("user", "assistant"):
            continue
        text = str(msg.get("content") or "")
        images = msg.get("images") or []
        blocks: list[dict[str, Any]] = []
        if images and role == "user":
            for img in images:
                mime, b64 = _split_data_url(str(img))
                blocks.append({"type": "image", "source": {"type": "base64", "media_type": mime, "data": b64}})
        if text or not blocks:
            blocks.append({"type": "text", "text": text or "请查看这张图片"})
        out.append({"role": role, "content": blocks})
    return out


def _format_messages_gemini(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for msg in messages:
        role = "model" if msg.get("role") == "assistant" else "user"
        text = str(msg.get("content") or "")
        images = msg.get("images") or []
        parts: list[dict[str, Any]] = []
        if images and role == "user":
            for img in images:
                mime, b64 = _split_data_url(str(img))
                parts.append({"inlineData": {"mimeType": mime, "data": b64}})
        if text or not parts:
            parts.append({"text": text or "请查看这张图片"})
        out.append({"role": role, "parts": parts})
    return out


def _extract_events_from_json_chunk(evt: dict[str, Any]) -> list[dict[str, str]]:
    """Extract normalized `thinking` and `text` chunks from Anthropic SSE, OpenAI SSE, Gemini v1beta SSE, or non-stream JSON."""
    out: list[dict[str, str]] = []
    # 1. Gemini native v1beta (`candidates[].content.parts[]` with `thought: true`)
    cands = evt.get("candidates")
    if isinstance(cands, list) and cands:
        parts = ((cands[0] or {}).get("content") or {}).get("parts") or []
        for part in parts:
            if not isinstance(part, dict):
                continue
            ptxt = part.get("text") or ""
            if not ptxt:
                continue
            if part.get("thought") is True:
                out.append({"kind": "thinking", "text": str(ptxt)})
            else:
                out.append({"kind": "text", "text": str(ptxt)})
        return out
    etype = evt.get("type")
    if etype == "content_block_delta":
        d = evt.get("delta") or {}
        th = d.get("thinking") or d.get("reasoning") or ""
        tx = d.get("text") or ""
        if th:
            out.append({"kind": "thinking", "text": str(th)})
        if tx:
            out.append({"kind": "text", "text": str(tx)})
        return out
    if etype == "message" or (isinstance(evt.get("content"), list) and not evt.get("choices")):
        for blk in evt.get("content") or []:
            if not isinstance(blk, dict):
                continue
            if blk.get("type") == "thinking" and blk.get("thinking"):
                out.append({"kind": "thinking", "text": str(blk["thinking"])})
            elif blk.get("type") == "text" and blk.get("text"):
                out.append({"kind": "text", "text": str(blk["text"])})
        return out
    choices = evt.get("choices") or []
    if choices:
        c0 = choices[0] or {}
        delta = c0.get("delta") or c0.get("message") or {}
        th = delta.get("reasoning_content") or delta.get("reasoning") or delta.get("thinking") or ""
        tx = delta.get("content") or ""
        if th:
            out.append({"kind": "thinking", "text": str(th)})
        if isinstance(tx, str) and tx:
            out.append({"kind": "text", "text": tx})
        elif isinstance(tx, list):
            for blk in tx:
                if isinstance(blk, dict):
                    if blk.get("type") == "thinking" and blk.get("thinking"):
                        out.append({"kind": "thinking", "text": str(blk["thinking"])})
                    elif blk.get("text"):
                        out.append({"kind": "text", "text": str(blk["text"])})
    return out


async def _split_inline_think_tags(
    raw_stream: AsyncGenerator[dict[str, str], None],
) -> AsyncGenerator[dict[str, str], None]:
    """Also route inline `<think>...</think>` blocks (DeepSeek-R1 / QwQ / local relays) into `thinking` events."""
    buf = ""
    in_think = False
    async for ev in raw_stream:
        if ev["kind"] == "thinking":
            yield ev
            continue
        buf += ev["text"]
        while buf:
            if not in_think:
                idx = buf.find("<think>")
                if idx != -1:
                    if idx > 0:
                        yield {"kind": "text", "text": buf[:idx]}
                    buf = buf[idx + 7 :]
                    in_think = True
                else:
                    safe = max(0, len(buf) - 7)
                    if safe > 0:
                        yield {"kind": "text", "text": buf[:safe]}
                        buf = buf[safe:]
                    break
            else:
                end = buf.find("</think>")
                if end != -1:
                    if end > 0:
                        yield {"kind": "thinking", "text": buf[:end]}
                    buf = buf[end + 8 :]
                    in_think = False
                else:
                    safe = max(0, len(buf) - 8)
                    if safe > 0:
                        yield {"kind": "thinking", "text": buf[:safe]}
                        buf = buf[safe:]
                    break
    if buf:
        yield {"kind": "thinking" if in_think else "text", "text": buf}


async def _raw_stream_multimodal_events(
    prov: dict[str, Any],
    model: str,
    system_prompt: str,
    messages: list[dict[str, Any]],
    temperature: float = 0.25,
    enable_thinking: bool = False,
) -> AsyncGenerator[dict[str, str], None]:
    protocol = prov.get("protocol", "openai")
    base_url = _normalize_base(prov.get("base_url", ""))
    api_key = prov.get("api_key", "")
    if not base_url:
        raise RuntimeError("Base URL 为空，请在 API 设置中填写服务地址。")
    if not model:
        raise RuntimeError("尚未选择模型，请点击「拉取模型」后选择具体模型 ID。")

    async with httpx.AsyncClient(timeout=120.0, follow_redirects=True) as client:
        # Gemini Native v1beta protocol (also auto-used when selecting a `gemini*` model on a multi-protocol relay!)
        use_gemini_native = protocol == "gemini_native" or (
            protocol == "anthropic_relay" and "gemini" in model.lower()
        )
        if use_gemini_native:
            g_base = re.sub(r"/v1beta(?:/openai)?$|/v1$", "", base_url)
            ep_sse = f"{g_base}/v1beta/models/{model}:streamGenerateContent?alt=sse"
            ep_sync = f"{g_base}/v1beta/models/{model}:generateContent"
            hdrs = {
                "content-type": "application/json",
                "x-goog-api-key": api_key,
                "Authorization": f"Bearer {api_key}",
            }
            gen_cfg: dict[str, Any] = {"temperature": temperature}
            if enable_thinking:
                gen_cfg["thinkingConfig"] = {"includeThoughts": True}
            base_g_payload: dict[str, Any] = {
                "systemInstruction": {"parts": [{"text": system_prompt}]},
                "contents": _format_messages_gemini(messages),
                "generationConfig": gen_cfg,
            }
            payload_variants = [base_g_payload]
            if enable_thinking:
                fallback_g = {
                    **base_g_payload,
                    "generationConfig": {"temperature": temperature},
                }
                payload_variants.append(fallback_g)

            last_err = ""
            for p_idx, g_payload in enumerate(payload_variants):
                for attempt in range(4):
                    async with client.stream("POST", ep_sse, headers=hdrs, json=g_payload) as resp:
                        ctype = (resp.headers.get("content-type") or "").lower()
                        if resp.status_code in (429, 502, 503, 529) and attempt < 3:
                            body = await resp.aread()
                            last_err = f"HTTP {resp.status_code}: {body.decode('utf-8', 'ignore')[:180]}"
                            await asyncio.sleep(1.0 * (attempt + 1))
                            continue
                        if resp.status_code == 400 and enable_thinking and p_idx == 0:
                            body = await resp.aread()
                            last_err = f"HTTP 400: {body.decode('utf-8', 'ignore')[:220]}"
                            break
                        if resp.status_code >= 400:
                            body = await resp.aread()
                            hint = "（上游限流/拥堵，已自动重试 3 次）" if resp.status_code in (429, 502, 503, 529) else ""
                            last_err = f"Gemini API HTTP {resp.status_code} ({ep_sse}){hint}: {body.decode('utf-8', 'ignore')[:220]}"
                            if resp.status_code == 404:
                                break
                            raise RuntimeError(last_err)
                        if "text/html" in ctype:
                            last_err = f"接口 {ep_sse} 返回了网页 HTML"
                            break
                        if "application/json" in ctype and "event-stream" not in ctype:
                            body = await resp.aread()
                            obj = json.loads(body.decode("utf-8", "ignore"))
                            items = obj if isinstance(obj, list) else [obj]
                            for item in items:
                                if isinstance(item, dict):
                                    if "error" in item:
                                        raise RuntimeError(f"Gemini API 错误：{item['error']}")
                                    for ev in _extract_events_from_json_chunk(item):
                                        yield ev
                            return
                        yielded_any = False
                        async for line in resp.aiter_lines():
                            if not line.startswith("data:"):
                                continue
                            raw = line[5:].strip()
                            if not raw or raw == "[DONE]":
                                continue
                            try:
                                evt = json.loads(raw)
                                if "error" in evt and not evt.get("candidates"):
                                    raise RuntimeError(f"Gemini API 流错误：{evt['error']}")
                                for ev in _extract_events_from_json_chunk(evt):
                                    yielded_any = True
                                    yield ev
                            except RuntimeError:
                                raise
                            except Exception:
                                continue
                        if yielded_any:
                            return
                        break
            # Fallback to non-stream `:generateContent` if SSE stream wasn't supported by relay
            r_sync = await client.post(ep_sync, headers=hdrs, json=payload_variants[-1])
            if r_sync.status_code >= 400:
                raise RuntimeError(f"Gemini API HTTP {r_sync.status_code}: {r_sync.text[:260]}")
            obj = r_sync.json()
            if "error" in obj:
                raise RuntimeError(f"Gemini API 错误：{obj['error']}")
            for ev in _extract_events_from_json_chunk(obj):
                yield ev
            return

        use_anthropic = protocol == "anthropic" or (
            protocol == "anthropic_relay" and ("claude" in model.lower() or "anthropic" in model.lower())
        )
        if use_anthropic:
            system_blocks = [{"type": "text", "text": system_prompt}] if system_prompt else []
            # Clean official Anthropic Messages API payload (compatible with adaptive-thinking models like claude-fable-5-2 AND standard Claude 3.5/3.7/4)
            clean_payload: dict[str, Any] = {
                "model": model,
                "max_tokens": 8192 if enable_thinking else 4096,
                "system": system_blocks,
                "messages": _format_messages_anthropic(messages),
                "stream": True,
            }
            if not enable_thinking:
                clean_payload["temperature"] = temperature

            endpoints = _candidate_endpoint(base_url, "/messages")
            header_sets = _anthropic_headers_variants(api_key, protocol)
            payload_variants = [clean_payload]
            if enable_thinking and protocol == "anthropic":
                # Official Anthropic endpoint accepts explicit thinking budget; fallback to clean adaptive payload on 400
                explicit_th = {**clean_payload, "thinking": {"type": "enabled", "budget_tokens": 4096}}
                payload_variants = [explicit_th, clean_payload]

            last_err = ""
            for ep in endpoints:
                for hdrs in header_sets:
                    for p_idx, payload in enumerate(payload_variants):
                        for attempt in range(4):
                            async with client.stream("POST", ep, headers=hdrs, json=payload) as resp:
                                ctype = (resp.headers.get("content-type") or "").lower()
                                if resp.status_code in (429, 502, 503, 529) and attempt < 3:
                                    body = await resp.aread()
                                    last_err = f"HTTP {resp.status_code} ({ep}): {body.decode('utf-8', 'ignore')[:180]}"
                                    ra = resp.headers.get("retry-after")
                                    wait_s = min(6.0, float(ra)) if (ra and ra.isdigit()) else (1.0 * (attempt + 1))
                                    await asyncio.sleep(wait_s)
                                    continue
                                if resp.status_code == 400 and p_idx == 0 and len(payload_variants) > 1:
                                    body = await resp.aread()
                                    last_err = f"HTTP 400: {body.decode('utf-8', 'ignore')[:220]}"
                                    break
                                if resp.status_code in (401, 403, 404) and protocol == "anthropic_relay":
                                    body = await resp.aread()
                                    last_err = f"HTTP {resp.status_code} ({ep}): {body.decode('utf-8', 'ignore')[:220]}"
                                    break
                                if resp.status_code >= 400:
                                    body = await resp.aread()
                                    hint = "（上游中转线路瞬时限流/拥堵，已自动重试 3 次，可稍后再试或临时切至其他模型）" if resp.status_code in (429, 502, 503, 529) else ""
                                    raise RuntimeError(f"Claude API HTTP {resp.status_code} ({ep}){hint}: {body.decode('utf-8', 'ignore')[:220]}")
                                if "text/html" in ctype:
                                    body = await resp.aread()
                                    last_err = f"接口 {ep} 返回了网页 HTML 而非模型数据流（请确认 Base URL 或中转站路径）"
                                    break
                                if "application/json" in ctype and "event-stream" not in ctype:
                                    body = await resp.aread()
                                    txt = body.decode("utf-8", "ignore").strip()
                                    if txt.startswith("<"):
                                        last_err = f"接口 {ep} 返回了网页 HTML 而非模型数据流"
                                        break
                                    obj = json.loads(txt)
                                    if "error" in obj:
                                        raise RuntimeError(f"Claude API 错误：{obj['error']}")
                                    for ev in _extract_events_from_json_chunk(obj):
                                        yield ev
                                    return
                                yielded_any = False
                                raw_preview: list[str] = []
                                async for line in resp.aiter_lines():
                                    if len(raw_preview) < 4 and line.strip():
                                        raw_preview.append(line.strip()[:160])
                                    if not line.startswith("data:"):
                                        continue
                                    raw = line[5:].strip()
                                    if not raw or raw == "[DONE]":
                                        continue
                                    try:
                                        evt = json.loads(raw)
                                        if evt.get("type") == "error" or ("error" in evt and not evt.get("choices")):
                                            raise RuntimeError(f"API 流错误：{evt.get('error') or evt}")
                                        for ev in _extract_events_from_json_chunk(evt):
                                            yielded_any = True
                                            yield ev
                                    except RuntimeError:
                                        raise
                                    except Exception:
                                        continue
                                if not yielded_any and raw_preview and raw_preview[0].startswith("<"):
                                    last_err = f"接口 {ep} 返回了网页 HTML，未输出模型内容"
                                    break
                                return
                        else:
                            continue
                        if last_err.startswith("HTTP 400:"):
                            continue
                        break
            raise RuntimeError(f"第三方连接失败：{last_err or '未获取到有效响应'}")

        # OpenAI-compatible protocol (supports vision `image_url` blocks & reasoning_content natively)
        headers = {"content-type": "application/json"}
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"
        payload = {
            "model": model,
            "temperature": temperature,
            "messages": _format_messages_openai(system_prompt, messages),
            "stream": True,
        }
        endpoints = _candidate_endpoint(base_url, "/chat/completions")
        last_err = ""
        for ep in endpoints:
            async with client.stream("POST", ep, headers=headers, json=payload) as resp:
                ctype = (resp.headers.get("content-type") or "").lower()
                if resp.status_code == 404 and len(endpoints) > 1:
                    body = await resp.aread()
                    last_err = f"HTTP 404 ({ep}): {body.decode('utf-8', 'ignore')[:200]}"
                    continue
                if resp.status_code >= 400:
                    body = await resp.aread()
                    raise RuntimeError(f"API HTTP {resp.status_code}: {body.decode('utf-8', 'ignore')[:260]}")
                if "text/html" in ctype:
                    last_err = f"接口 {ep} 返回了网页 HTML 而非模型数据流"
                    continue
                if "application/json" in ctype and "event-stream" not in ctype:
                    body = await resp.aread()
                    obj = json.loads(body.decode("utf-8", "ignore"))
                    if "error" in obj:
                        raise RuntimeError(f"API 错误：{obj['error']}")
                    for ev in _extract_events_from_json_chunk(obj):
                        yield ev
                    return
                async for line in resp.aiter_lines():
                    if not line.startswith("data:"):
                        continue
                    raw = line[5:].strip()
                    if not raw or raw == "[DONE]":
                        continue
                    try:
                        evt = json.loads(raw)
                        if "error" in evt and not evt.get("choices"):
                            raise RuntimeError(f"API 流错误：{evt['error']}")
                        for ev in _extract_events_from_json_chunk(evt):
                            yield ev
                    except RuntimeError:
                        raise
                    except Exception:
                        continue
                return
        raise RuntimeError(f"API 连接失败：{last_err or '未获取到有效响应'}")


async def stream_multimodal_events(
    prov: dict[str, Any],
    model: str,
    system_prompt: str,
    messages: list[dict[str, Any]],
    temperature: float = 0.25,
    enable_thinking: bool = False,
) -> AsyncGenerator[dict[str, str], None]:
    """Stream structured `thinking` and `text` chunks across OpenAI, Anthropic, and 3rd-party relays."""
    async for ev in _split_inline_think_tags(
        _raw_stream_multimodal_events(prov, model, system_prompt, messages, temperature=temperature, enable_thinking=enable_thinking)
    ):
        yield ev


async def stream_multimodal_messages(
    prov: dict[str, Any],
    model: str,
    system_prompt: str,
    messages: list[dict[str, Any]],
    temperature: float = 0.25,
) -> AsyncGenerator[str, None]:
    """Backward-compatible text-only token stream (filters out reasoning/thinking tokens for structured callers)."""
    async for ev in stream_multimodal_events(prov, model, system_prompt, messages, temperature=temperature, enable_thinking=False):
        if ev["kind"] == "text":
            yield ev["text"]


async def stream_llm_completion(
    prov: dict[str, Any],
    model: str,
    system_prompt: str,
    user_prompt: str,
    temperature: float = 0.25,
) -> AsyncGenerator[str, None]:
    """Single-turn streaming convenience wrapper over `stream_multimodal_messages`."""
    async for delta in stream_multimodal_messages(
        prov, model, system_prompt, [{"role": "user", "content": user_prompt}], temperature=temperature
    ):
        yield delta


async def complete_llm_text(
    system_prompt: str,
    user_prompt: str,
    role: str = "writing",
    temperature: float = 0.2,
) -> str | None:
    prov, chosen_model = resolve_role_provider(role)
    if not prov or not chosen_model or (not prov.get("api_key") and prov.get("region") != "local"):
        return None
    parts: list[str] = []
    async for tok in stream_llm_completion(prov, chosen_model, system_prompt, user_prompt, temperature=temperature):
        parts.append(tok)
    return "".join(parts)


def _is_dashscope_image_route(prov: dict[str, Any], model: str) -> bool:
    base = str(prov.get("base_url") or "").lower()
    m = (model or "").lower()
    if "dashscope.aliyuncs.com" in base or ".maas.aliyuncs.com" in base:
        return True
    if prov.get("id") == "dashscope" and any(k in m for k in ("qwen-image", "wan", "z-image")):
        return True
    return False


def _dashscope_multimodal_url(base_url: str) -> str:
    root = re.sub(r"/(compatible-mode|api)/v1.*$", "", base_url.strip().rstrip("/"))
    root = re.sub(r"/v1$", "", root)
    return f"{root}/api/v1/services/aigc/multimodal-generation/generation"


def _dashscope_size(size: str) -> str:
    s = (size or "1024x1024").strip().lower().replace("×", "x")
    mapping = {
        "1664x928": "1664*928",
        "1536x1024": "1472*1104",
        "1472x1104": "1472*1104",
        "1472x1140": "1472*1140",
        "1328x1328": "1328*1328",
        "1024x1024": "1024*1024",
        "512x512": "1024*1024",
    }
    if s in mapping:
        return mapping[s]
    return s.replace("x", "*")


def _openai_image_size(size: str) -> str:
    """Normalize custom aspect sizes (e.g., 1664x928 / 1472x1104) to GPT-Image supported presets."""
    s = (size or "1024x1024").strip().lower().replace("×", "x").replace("*", "x")
    if s in ("1024x1024", "1536x1024", "1024x1536"):
        return s
    if s in ("1664x928", "1472x1104", "1472x1140", "1792x1024"):
        return "1536x1024"
    return "1536x1024" if "x" in s and int(s.split("x")[0]) > int(s.split("x")[1]) else "1024x1024"


def list_configured_image_models() -> list[dict[str, str]]:
    """Return all configured providers + image-capable models for quick switching in DiagramStudio."""
    cfg = load_settings()
    out: list[dict[str, str]] = []
    img_kw = ("image", "wan", "flux", "dall", "imagen", "sdxl", "kolors", "cogview")
    seen: set[tuple[str, str]] = set()
    # Active routed image model first
    cur_r = cfg.get("routing", {}).get("image") or {}
    cur_pid = str(cur_r.get("provider_id") or "")
    cur_m = str(cur_r.get("model") or "")
    for p in cfg.get("providers", []):
        if not p.get("api_key") and p.get("region") != "local":
            continue
        pid = p["id"]
        pname = p.get("name", pid)
        candidates = [m for m in (p.get("models") or []) if any(k in m.lower() for k in img_kw)]
        if pid == cur_pid and cur_m and cur_m not in candidates:
            candidates.insert(0, cur_m)
        if not candidates and p.get("default_model") and any(k in p["default_model"].lower() for k in img_kw):
            candidates.append(p["default_model"])
        for m in candidates[:12]:
            key = (pid, m)
            if key not in seen:
                seen.add(key)
                out.append({
                    "provider_id": pid,
                    "provider_name": pname,
                    "model": m,
                    "active": "true" if (pid == cur_pid and m == cur_m) else "false",
                })
    # Sort active first, then pro/2.6 models higher
    out.sort(key=lambda x: (0 if x["active"] == "true" else 1, 0 if ("pro" in x["model"].lower() or "2.6" in x["model"].lower()) else 1))
    return out


async def generate_ai_image_b64(
    prompt: str,
    size: str = "1024x1024",
    reference_images: list[str] | None = None,
    provider_id: str | None = None,
    model_override: str | None = None,
) -> dict[str, Any]:
    """Multi-protocol AI image generation supporting DashScope/MaaS Qwen-Image & OpenAI/Relay GPT-Image."""
    cfg = load_settings()
    if provider_id:
        prov = next((p for p in cfg["providers"] if p["id"] == provider_id), None)
        model = (model_override or (prov.get("default_model") if prov else "") or "").strip()
        if not model and prov and prov.get("models"):
            model = prov["models"][0]
    else:
        prov, model = resolve_role_provider("image")
        if model_override:
            model = model_override.strip()

    if not prov or (not prov.get("api_key") and prov.get("region") != "local") or not model:
        return {"ok": False, "reason": "no_image_api_key"}

    refs = [r.strip() for r in (reference_images or []) if isinstance(r, str) and r.strip()]
    api_key = prov.get("api_key", "")
    headers_json = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}

    try:
        async with httpx.AsyncClient(timeout=180.0, follow_redirects=True) as client:
            # --- Route 1: Aliyun DashScope / MaaS Native Multimodal Image API (qwen-image-3.0-pro, wan2.7, etc.) ---
            if _is_dashscope_image_route(prov, model):
                url = _dashscope_multimodal_url(prov["base_url"])
                ds_sz = _dashscope_size(size)

                async def _call_dashscope(use_refs: bool) -> httpx.Response:
                    content_blocks: list[dict[str, Any]] = []
                    if use_refs:
                        for rf in refs[:2]:
                            data_url = rf if rf.startswith("data:") or rf.startswith("http") else f"data:image/png;base64,{rf}"
                            content_blocks.append({"image": data_url})
                    content_blocks.append({"text": prompt})
                    payload = {
                        "model": model,
                        "input": {"messages": [{"role": "user", "content": content_blocks}]},
                        "parameters": {"size": ds_sz, "watermark": False},
                    }
                    return await client.post(url, headers=headers_json, json=payload)

                # Only DashScope image-edit models accept reference image input; pure T2I models (e.g. qwen-image-3.0-pro) hang if given an image block!
                dashscope_supports_ref = bool(refs) and ("edit" in model.lower())
                r = await _call_dashscope(use_refs=dashscope_supports_ref)
                if r.status_code >= 400 and dashscope_supports_ref:
                    r = await _call_dashscope(use_refs=False)
                if r.status_code >= 400:
                    return {"ok": False, "reason": f"DashScope HTTP {r.status_code}: {r.text[:220]}"}

                data = r.json()
                img_url = ""
                choices = (data.get("output") or {}).get("choices") or []
                for ch in choices:
                    for blk in (ch.get("message") or {}).get("content") or []:
                        if isinstance(blk, dict) and blk.get("image"):
                            img_url = str(blk["image"])
                            break
                if not img_url:
                    results = (data.get("output") or {}).get("results") or []
                    if results and isinstance(results[0], dict):
                        img_url = str(results[0].get("url") or "")
                if not img_url:
                    return {"ok": False, "reason": f"千问生图未返回图片地址: {str(data)[:180]}"}
                if img_url.startswith("data:image"):
                    _, b64_raw = _split_data_url(img_url)
                    return {"ok": True, "b64": b64_raw, "mime": "image/png", "provider": prov["name"], "model": model}
                img_r = await client.get(img_url)
                if img_r.status_code >= 400:
                    return {"ok": False, "reason": f"下载生成图片失败 HTTP {img_r.status_code}"}
                return {
                    "ok": True,
                    "b64": base64.b64encode(img_r.content).decode("ascii"),
                    "mime": img_r.headers.get("content-type", "image/png").split(";")[0],
                    "provider": prov["name"],
                    "model": model,
                }

            # --- Route 2: OpenAI / GPT-Image / Relay (/images/edits with ref -> /images/generations) ---
            base = _normalize_base(prov["base_url"])
            oai_size = _openai_image_size(size)
            r: httpx.Response | None = None
            if refs:
                try:
                    files_list = []
                    for idx, rf in enumerate(refs[:2]):
                        mime, b64_raw = _split_data_url(rf) if rf.startswith("data:") else ("image/png", rf)
                        ext = "jpg" if "jpeg" in mime else "png"
                        files_list.append(("image", (f"ref_{idx}.{ext}", base64.b64decode(b64_raw), mime)))
                    r_edit = await client.post(
                        f"{base}/images/edits",
                        headers={"Authorization": f"Bearer {api_key}"},
                        data={"model": model, "prompt": prompt, "size": oai_size},
                        files=files_list,
                    )
                    if r_edit.status_code < 400:
                        r = r_edit
                except Exception:
                    r = None

            if r is None:
                is_gpt_image = "gpt-image" in model.lower()
                payload: dict[str, Any] = {"model": model, "prompt": prompt, "size": oai_size, "n": 1}
                if not is_gpt_image:
                    payload["response_format"] = "b64_json"
                r = await client.post(f"{base}/images/generations", headers=headers_json, json=payload)
                if r.status_code >= 400 and "response_format" in payload:
                    payload.pop("response_format", None)
                    r = await client.post(f"{base}/images/generations", headers=headers_json, json=payload)
                if r.status_code == 404 and is_gpt_image and not model.endswith("-1k"):
                    # Some GPT-Image relays expose `<model>-1k` on /images/generations while `<model>` is on /images/edits
                    payload_1k = {**payload, "model": f"{model}-1k"}
                    r_1k = await client.post(f"{base}/images/generations", headers=headers_json, json=payload_1k)
                    if r_1k.status_code < 400:
                        r = r_1k
                        model = f"{model}-1k"

            if r.status_code >= 400:
                return {"ok": False, "reason": f"HTTP {r.status_code}: {r.text[:220]}"}
            j = r.json()
            item = (j.get("data") or [{}])[0]
            if item.get("b64_json"):
                return {"ok": True, "b64": item["b64_json"], "mime": "image/png", "provider": prov["name"], "model": model}
            if item.get("url"):
                img_r = await client.get(item["url"])
                if img_r.status_code >= 400:
                    return {"ok": False, "reason": f"下载生成图片失败 HTTP {img_r.status_code}"}
                return {
                    "ok": True,
                    "b64": base64.b64encode(img_r.content).decode("ascii"),
                    "mime": img_r.headers.get("content-type", "image/png").split(";")[0],
                    "provider": prov["name"],
                    "model": model,
                }
            return {"ok": False, "reason": "图像接口未返回内容"}
    except Exception as e:
        return {"ok": False, "reason": str(e)}


# ---------- Structured Edit Extraction & Section-Scoped Sentence Polishing ----------
def _split_manuscript_into_sections(text: str) -> list[dict[str, Any]]:
    """Split a manuscript into logical sections (LaTeX `\\section` or Markdown `## `) or ~450-word paragraph chunks
    so English polishing ALWAYS proceeds section-by-section / sentence-by-sentence rather than rewriting the whole paper at once."""
    src = (text or "").replace("\r\n", "\n").strip()
    if not src:
        return []
    heading_re = re.compile(
        r"(?m)^((?:\\(?:sub)?section\*?\{(?:[^{}]|\{[^{}]*\})*\}|#{1,3}\s+[^\n]+))$"
    )
    matches = list(heading_re.finditer(src))
    raw_sections: list[dict[str, Any]] = []
    if matches:
        if matches[0].start() > 0:
            lead = src[: matches[0].start()].strip()
            if len(lead.split()) >= 12:
                raw_sections.append({"title": "开篇 / Abstract", "text": lead})
        for idx, m in enumerate(matches):
            start = m.start()
            end = matches[idx + 1].start() if idx + 1 < len(matches) else len(src)
            chunk = src[start:end].strip()
            raw_h = m.group(1).strip()
            clean_h = re.sub(r"^\\(?:sub)?section\*?\{((?:[^{}]|\{[^{}]*\})*)\}$", r"\1", raw_h)
            clean_h = re.sub(r"^#{1,3}\s+", "", clean_h).strip() or f"Section {idx + 1}"
            if len(chunk.split()) >= 6:
                raw_sections.append({"title": clean_h, "text": chunk})
    else:
        paras = [p.strip() for p in re.split(r"\n[ \t]*\n+", src) if p.strip()]
        buf: list[str] = []
        wc = 0
        part = 1
        for p in paras:
            pw = len(p.split())
            if buf and wc + pw > 480:
                raw_sections.append({"title": f"片段 {part}", "text": "\n\n".join(buf)})
                part += 1
                buf = [p]
                wc = pw
            else:
                buf.append(p)
                wc += pw
        if buf:
            raw_sections.append({"title": f"片段 {part}" if part > 1 else "当前全文", "text": "\n\n".join(buf)})

    # Sub-chunk any single huge section (> 750 words) along paragraph boundaries so every sentence gets careful review
    final_sections: list[dict[str, Any]] = []
    for sec in raw_sections:
        if len(sec["text"].split()) <= 750:
            final_sections.append(sec)
            continue
        paras = [p.strip() for p in re.split(r"\n[ \t]*\n+", sec["text"]) if p.strip()]
        buf, wc, sub = [], 0, 1
        for p in paras:
            pw = len(p.split())
            if buf and wc + pw > 520:
                final_sections.append({"title": f"{sec['title']} (Part {sub})", "text": "\n\n".join(buf)})
                sub += 1
                buf = [p]
                wc = pw
            else:
                buf.append(p)
                wc += pw
        if buf:
            final_sections.append({"title": f"{sec['title']} (Part {sub})" if sub > 1 else sec["title"], "text": "\n\n".join(buf)})
    return final_sections


def _extract_edit_cards(markdown_text: str) -> list[dict[str, Any]]:
    m = re.search(r"```json_edits\s*([\s\S]*?)```", markdown_text)
    if m:
        try:
            items = json.loads(m.group(1))
            if isinstance(items, list):
                out: list[dict[str, Any]] = []
                for i, it in enumerate(items, 1):
                    if not isinstance(it, dict):
                        continue
                    orig = str(it.get("original") or "").strip()
                    rev = str(it.get("revised") or orig).strip()
                    if not orig:
                        continue
                    action_flag = str(it.get("action") or "").strip().lower()
                    is_keep = action_flag == "keep" or (rev == orig)
                    out.append({
                        "id": f"edit-{i}",
                        "location": str(it.get("location") or "").strip(),
                        "original": orig,
                        "revised": orig if is_keep else rev,
                        "tag": str(it.get("tag") or ("原句地道" if is_keep else "表达")),
                        "reason": str(it.get("reason") or ("该句表达自然地道，与上下文衔接顺畅，建议保留原句。" if is_keep else "")),
                        "keep": is_keep,
                        "status": "keep" if is_keep else "pending",
                    })
                return out
        except Exception:
            pass
    return []


async def stream_academic_agent(
    mode: str,
    text: str,
    instruction: str = "",
    section: str = "introduction",
    venue: str = "CVPR / ICCV",
    source_type: str = "auto",
    section_index: int | None = None,
    section_name: str | None = None,
    provider_id: str | None = None,
    model: str | None = None,
) -> AsyncGenerator[dict[str, Any], None]:
    """Live LLM academic agent loop with gated retrieval, locked multimodal glossary, and 2-step fluency smoothing."""
    prov, chosen_model = resolve_role_provider("writing", provider_id, model)
    has_live_llm = bool(prov and chosen_model and (prov.get("api_key") or prov.get("region") == "local"))

    if not has_live_llm:
        yield {
            "type": "need_api_key",
            "message": "请先在「配置 API」中填写模型密钥并拉取选择具体模型。所有论文诊断、润色、翻译与审稿均由大模型通读全文后实时生成，不提供离线猜测。",
        }
        return

    cfg = load_settings()
    prefs = cfg.get("preferences", {})
    style_strength = str(prefs.get("style_strength") or "balanced")  # natural | balanced | venue_strict
    first_mention_en = bool(prefs.get("first_mention_en", True))

    # 0. Guard against one-shot whole-paper English polishing: scope strictly to ONE section/chunk at a time
    work_text = text
    polish_scope_info: dict[str, Any] | None = None
    if mode == "polish":
        sections_list = _split_manuscript_into_sections(text)
        total_words = len((text or "").split())
        if len(sections_list) >= 2 and (total_words > 550 or section_index is not None or (section_name and section_name.strip())):
            chosen_idx = 0
            if section_index is not None and 0 <= section_index < len(sections_list):
                chosen_idx = section_index
            elif section_name and section_name.strip():
                q_low = section_name.strip().lower()
                for si, sc in enumerate(sections_list):
                    if q_low in sc["title"].lower():
                        chosen_idx = si
                        break
            work_text = sections_list[chosen_idx]["text"]
            polish_scope_info = {
                "current_section": sections_list[chosen_idx]["title"],
                "section_index": chosen_idx,
                "total_sections": len(sections_list),
                "sections": [s["title"] for s in sections_list],
            }
            yield {
                "type": "polish_scope",
                **polish_scope_info,
            }
            yield {
                "type": "tool_result",
                "tool": "section_scope",
                "summary": (
                    f"为避免一次性改完导致前后文不通，本次聚焦第 {chosen_idx + 1}/{len(sections_list)} 节"
                    f"「{sections_list[chosen_idx]['title']}」逐句给出修改建议（审阅后再继续下一节）"
                ),
            }

    # 1. Strict Language Isolation & Similarity Gating: NEVER inject English vector exemplars into `en2zh`!
    exemplar_block = ""
    if mode != "en2zh" and style_strength != "natural":
        k_top = 3 if style_strength == "balanced" else 5
        yield {"type": "tool_start", "tool": "retrieve.py", "label": f"正在按阈值门控检索 {venue} 同章节母语例句..."}
        corpus_res = retrieve_native_examples(" ".join(work_text.split()[:80]), section=section if section != "all" else None, group="native", k=k_top)
        gated = [r for r in corpus_res["results"] if float(r.get("score", 0)) >= 0.18][:k_top]
        exemplar_block = "\n".join(
            f"- [{r['venue']} {r['year']} | {r['section']}] {r['text']}" for r in gated
        )
        yield {
            "type": "tool_result",
            "tool": "retrieve.py",
            "summary": f"通过相似度门控精选 {len(gated)} 条同域例句（仅作学术动词与语域参考，不生搬硬套句法）",
        }

    # 2. Multimodal DL Glossary Lock + Skill Rules
    yield {"type": "tool_start", "tool": "glossary.py", "label": "锁定多模态深度学习术语表与学科写作规范..."}
    gloss = extract_glossary(work_text)
    locked_terms = match_glossary_in_text(work_text)
    skill_rules = load_skill_context(mode, section=section if section != "all" else "introduction")
    yield {
        "type": "tool_result",
        "tool": "glossary.py",
        "summary": f"已锁定 {len(gloss['acronyms'])} 个缩写 · {len(locked_terms)} 条多模态术语译法",
    }

    locked_term_block = "\n".join(
        f"- {it['en']} => {it['zh']}" + ("（建议保留英文）" if it.get("keep_en") else "")
        for it in locked_terms[:28]
    )
    custom_style = get_active_custom_style_guidance()

    eff_src = source_type
    if eff_src == "auto":
        eff_src = "latex" if re.search(r"\\(?:section|subsection|begin\{|cite\{|textbf\{)", text or "") else "docx"
    if eff_src in ("latex", "tex", "latex_dir"):
        format_lock = (
            "STRICT FORMAT LOCK (LaTeX source): Preserve ALL LaTeX commands, environments, comments (`% ...`), "
            "`\\section{}`, `\\textbf{}`, `\\emph{}`, `\\cite{}`, `\\ref{}`, `\\label{}`, and math delimiters verbatim. "
            "NEVER introduce Markdown syntax (`## `, `**bold**`, `*italic*`), and NEVER merge/split paragraph blank lines unless explicitly requested.\n"
        )
    else:
        format_lock = (
            "STRICT FORMAT LOCK (Word/Markdown document): Preserve ALL heading prefixes (`## `, `### `), inline bold/italic (`**...**`, `*...*`), "
            "image placeholders (`![Figure](...)`), Markdown table pipes (`| ... |`), and `$...$` / `$$...$$` math verbatim. "
            "NEVER introduce raw LaTeX text commands (`\\section{}`, `\\textbf{}`, `\\emph{}`, `\\begin{equation}`), "
            "and NEVER merge or split paragraph boundaries (`\\n\\n`) inside an edit card so original Word formatting stays 100% identical on export.\n"
        )

    system_prompt = (
        f"You are PaperHarness, an elite multimodal deep learning co-author targeting {venue}.\n"
        "Invariants: NEVER change numbers, metrics, datasets, model names, \\cite{}, \\ref{}, or math formulas; NEVER fabricate claims/refs.\n"
        + format_lock
        + "Fluency rule: Prioritize natural paragraph flow and logical cohesion over rigid sentence-by-sentence copying.\n"
        "For Chinese output, enforce full-width Chinese punctuation with zero redundant spaces.\n"
        + ("For Chinese translation, bracket the original English term on its first appearance when helpful (e.g., 交叉注意力（cross-attention）).\n" if first_mention_en and mode == "en2zh" else "")
        + (f"\nLocked Domain Glossary (MUST honor exact preferred translations):\n{locked_term_block}\n" if locked_term_block else "")
        + (f"\nActive Custom Style Baselines:\n{custom_style}\n" if custom_style else "")
        + f"\n{skill_rules}"
    )

    directives = {
        "polish": (
            "SENTENCE-BY-SENTENCE COHESIVE POLISH (STRICT RULES):\n"
            "1. First read the ENTIRE provided section/paragraphs to understand discourse flow, tense, and topic-comment transitions so consecutive sentences read smoothly together (NEVER cause choppy or incoherent prose).\n"
            "2. NEVER rewrite the whole article or an entire multi-sentence paragraph in one block. Inspect EVERY prose sentence in order, one sentence per item.\n"
            "3. First give a brief Chinese paragraph-level flow summary (3–5 bullets), then output a single ```json_edits``` JSON array covering EVERY prose sentence in order:\n"
            '   [{"location":"P1·S1","action":"suggest|keep","original":"<exact single verbatim sentence from source>","revised":"<context-coherent polished sentence, or identical to original when action=keep>","tag":"表达|逻辑衔接|语法|简洁|防过度声称|术语|原句地道","reason":"<中文说明：指出原句问题、改动依据以及与前后句的衔接逻辑；若原句已自然地道，设 action=keep 并说明建议保留>"}]\n'
            "4. Hard constraints: Each `original` MUST be ONE single verbatim sentence (only split a >45-word run-on sentence if truly necessary); NEVER merge multiple sentences into one card; preserve exact math/citations/markup; if a sentence is already native and flows well, set `action`:`keep` rather than forcing awkward changes."
        ),
        "zh2en": 'Translate the Chinese draft into native top-venue English by rebuilding sentence syntax naturally (zero translationese). Output polished English + ```json_edits``` mapping source paragraphs to English.',
        "en2zh": "Translate the English paper into natural, publication-grade Chinese without translationese, preserving all LaTeX math, citations, and locked domain terms.",
        "mimic": "Align rhetoric, transitions, and LaTeX conventions to the target venue style without copying content. Output a 6-dimension blueprint + ```json_edits```.",
        "review": "Act as a strict Area Chair for the target venue. Read the paper carefully and output a 5-dimension Scorecard, Major Concerns, Claim Calibration flags, and P0/P1/P2 Action Items in Chinese.",
    }

    # 3. Two-Step Fluency Smoothing for Translation (`en2zh` / `zh2en`): Draft -> De-Translationese Smooth -> Consistency Audit
    if mode in ("en2zh", "zh2en"):
        yield {"type": "tool_start", "tool": "step1_draft", "label": f"第 1/2 步：由 {prov['name']} ({chosen_model}) 忠实直译并锁定全部术语与公式..."}
        draft_prompt = (
            f"Step 1 (Faithful Terminology-Locked Draft): {directives[mode]}\n"
            + (f"Author instruction: {instruction}\n" if instruction.strip() else "")
            + (f"\nHigh-relevance verb/tone exemplars (reference only, never stitch awkwardly):\n{exemplar_block}\n" if exemplar_block else "")
            + f"\nSource Manuscript:\n\"\"\"\n{text}\n\"\"\""
        )
        draft_parts: list[str] = []
        try:
            async for delta in stream_llm_completion(prov, chosen_model, system_prompt, draft_prompt, temperature=0.2):
                draft_parts.append(delta)
        except Exception as e:
            yield {"type": "error", "message": f"{prov['name']} ({chosen_model}) 调用失败：{e}"}
            return
        draft_text = "".join(draft_parts).strip()
        yield {"type": "tool_result", "tool": "step1_draft", "summary": "忠实初译完成，进入第 2 步脱稿顺句与去翻译腔"}

        yield {"type": "tool_start", "tool": "step2_smooth", "label": "第 2/2 步：脱稿顺句消除翻译腔、衔接段落并核对术语一致..."}
        smooth_sys = (
            "You are a senior native academic editor specializing in de-translationese smoothing.\n"
            "Rewrite the draft below so it reads effortlessly like a native top-venue paper while keeping 100% factual accuracy, "
            "all LaTeX equations/citations/numbers, and every locked glossary term intact.\n"
            + format_lock
            + ("Break up stacked Chinese '的/进行/被' clauses, ensure smooth topic continuity across adjacent sentences, and use crisp full-width Chinese punctuation.\n" if mode == "en2zh" else "Rebuild stiff Chinese-ordered English clauses into crisp, active academic English and include a ```json_edits``` block mapping source paragraphs to final English.\n")
            + (f"Locked Glossary (DO NOT alter these translations):\n{locked_term_block}\n" if locked_term_block else "")
        )
        smooth_parts: list[str] = []
        try:
            async for delta in stream_llm_completion(prov, chosen_model, smooth_sys, f"Draft to smooth:\n\"\"\"\n{draft_text}\n\"\"\"", temperature=0.22):
                smooth_parts.append(delta)
                yield {"type": "token", "text": delta}
        except Exception as e:
            yield {"type": "error", "message": f"顺句润色阶段失败：{e}"}
            return

        final_out = "".join(smooth_parts)
        if mode == "en2zh" and locked_terms:
            warns = check_translation_consistency(text, final_out)
            yield {
                "type": "tool_result",
                "tool": "step2_smooth",
                "summary": "顺句完成 · 全部锁定术语一致性校验通过" if not warns else f"顺句完成 · 检出 {len(warns)} 处术语提醒：" + "；".join(f"{w['en']}→{w['expected']}" for w in warns[:4]),
            }
        else:
            yield {"type": "tool_result", "tool": "step2_smooth", "summary": "脱稿顺句完成，已消除翻译腔"}

        edits = _extract_edit_cards(final_out)
        if edits:
            yield {"type": "edits", "edits": edits}
        yield {"type": "done", "provider": prov["name"], "model": chosen_model}
        return

    user_prompt = (
        f"Task: {directives.get(mode, directives['polish'])}\n"
        + (f"Author instruction: {instruction}\n" if instruction.strip() else "")
        + (
            f"Scoped Section ({polish_scope_info['section_index'] + 1}/{polish_scope_info['total_sections']}): {polish_scope_info['current_section']}\n"
            if polish_scope_info
            else ""
        )
        + (f"\nStyle exemplars (verb/tone reference ONLY — never force awkward phrasing):\n{exemplar_block}\n" if exemplar_block else "")
        + f"\nManuscript:\n\"\"\"\n{work_text}\n\"\"\""
    )

    yield {"type": "tool_start", "tool": prov["name"], "label": f"正在由 {prov['name']} ({chosen_model}) 通读论文并流式分析..."}
    parts: list[str] = []
    try:
        async for delta in stream_llm_completion(prov, chosen_model, system_prompt, user_prompt):
            parts.append(delta)
            yield {"type": "token", "text": delta}
    except Exception as e:
        yield {"type": "error", "message": f"{prov['name']} ({chosen_model}) 调用失败：{e}"}
        return

    edits = _extract_edit_cards("".join(parts))
    if edits:
        yield {"type": "edits", "edits": edits}
    yield {"type": "done", "provider": prov["name"], "model": chosen_model}


def _apply_surgical_source_edits(
    content: str,
    edits: list[dict[str, Any]],
) -> tuple[str, list[dict[str, Any]], int]:
    """Apply surgical `original -> revised` edits cleanly onto source content, with normalized-whitespace fallback."""
    updated = content
    applied: list[dict[str, Any]] = []
    missed = 0
    for idx, ed in enumerate(edits, 1):
        if not isinstance(ed, dict):
            continue
        orig = str(ed.get("original") or "")
        rev = str(ed.get("revised") if ed.get("revised") is not None else orig)
        if not orig.strip():
            # Allow explicit insertion when `insert_after` is provided
            anchor = str(ed.get("insert_after") or "").strip()
            if anchor and anchor in updated and rev.strip():
                pos = updated.find(anchor) + len(anchor)
                updated = updated[:pos] + "\n\n" + rev.strip() + updated[pos:]
                applied.append({
                    "id": f"se-{idx}",
                    "location": str(ed.get("location") or "插入位置"),
                    "original": "",
                    "revised": rev.strip(),
                    "reason": str(ed.get("reason") or "按指令新增内容"),
                })
            else:
                missed += 1
            continue
        if orig in updated:
            updated = updated.replace(orig, rev, 1)
            applied.append({
                "id": f"se-{idx}",
                "location": str(ed.get("location") or f"修改 #{idx}"),
                "original": orig,
                "revised": rev,
                "reason": str(ed.get("reason") or ""),
            })
            continue
        # Fallback: tolerate minor line-ending or trailing-space differences
        orig_stripped = orig.strip()
        if orig_stripped and orig_stripped in updated:
            updated = updated.replace(orig_stripped, rev.strip(), 1)
            applied.append({
                "id": f"se-{idx}",
                "location": str(ed.get("location") or f"修改 #{idx}"),
                "original": orig_stripped,
                "revised": rev.strip(),
                "reason": str(ed.get("reason") or ""),
            })
            continue
        # Regex whitespace-tolerant match for single-paragraph edits
        esc_tokens = [re.escape(tok) for tok in orig_stripped.split()]
        if len(esc_tokens) >= 4:
            pat = re.compile(r"\s+".join(esc_tokens))
            m = pat.search(updated)
            if m:
                matched_raw = m.group(0)
                updated = updated[: m.start()] + rev.strip() + updated[m.end() :]
                applied.append({
                    "id": f"se-{idx}",
                    "location": str(ed.get("location") or f"修改 #{idx}"),
                    "original": matched_raw,
                    "revised": rev.strip(),
                    "reason": str(ed.get("reason") or ""),
                })
                continue
        missed += 1
    return updated, applied, missed


async def stream_source_edit_agent(
    content: str,
    instruction: str,
    source_type: str = "auto",
    venue: str = "CVPR / ICCV",
    selected_text: str = "",
    selection_start: int | None = None,
    selection_end: int | None = None,
    cursor_line: int | None = None,
) -> AsyncGenerator[dict[str, Any], None]:
    """Surgical, format-locked Source Editor Agent powered by the floating command bar (`需要更改什么？`)."""
    prov, chosen_model = resolve_role_provider("writing")
    if not prov or not chosen_model or (not prov.get("api_key") and prov.get("region") != "local"):
        yield {
            "type": "need_api_key",
            "message": "请先在「配置 API」中配置主力写作模型，即可在源码编辑区使用智能体改稿。",
        }
        return

    inst = (instruction or "").strip()
    if not inst:
        yield {"type": "error", "message": "请输入需要更改的要求"}
        return

    src_kind = (source_type or "auto").lower()
    if src_kind in ("latex", "tex", "latex_dir"):
        format_lock = (
            "FORMAT LOCK (LaTeX): 严格保持 LaTeX 语法（\\section, \\cite, \\eqref, \\label, \\begin{equation}/\\begin{align}）。"
            "绝不注入 Markdown 标记（如 ## 或 **粗体**），严禁破坏 % 注释或已有 \\label{}。"
        )
    elif src_kind in ("docx", "word"):
        format_lock = (
            "FORMAT LOCK (Word .docx): 严格保持 Word/Markdown 格式（## 标题、**粗体**、$...$/$$...$$、![Figure](...) 图片占位与表格管道符）。"
            "绝不注入 LaTeX 文档命令（如 \\section、\\textbf、\\begin{equation}），不要随意拆散或合并未要求修改的段落。"
        )
    else:
        format_lock = (
            "FORMAT LOCK: 严格延续原稿已有的语法格式（LaTeX 保持 LaTeX，Markdown 保持 Markdown），绝不混入异构标记，保持公式与引用键原样完整。"
        )

    has_valid_selection = (
        bool(selected_text)
        and selection_start is not None
        and selection_end is not None
        and 0 <= selection_start < selection_end <= len(content)
        and content[selection_start:selection_end] == selected_text
    )

    # Optionally consult 3,000-paper corpus when instruction involves polishing / rewriting / phrasing / formula framing
    corpus_note = ""
    if re.search(r"润色|改写|地道|学术|英文|公式|polish|rewrite|formal|concise|equation", inst, re.I):
        probe_src = selected_text if has_valid_selection else content[:1200]
        try:
            c_res = retrieve_native_examples(f"{inst} {probe_src[:300]}", group="native", k=4)
            hits = c_res.get("results") or []
            if hits:
                corpus_note = "\n参考 3,000 篇顶会母语语料风格例句：\n" + "\n".join(
                    f"- [{h.get('venue')} {h.get('year')}] {h.get('text', '')[:200]}" for h in hits[:4]
                )
        except Exception:
            corpus_note = ""

    yield {
        "type": "tool_start",
        "label": (
            f"智能体 ({chosen_model}) 正在按要求修改选中区间…"
            if has_valid_selection
            else f"智能体 ({chosen_model}) 正在通读源码并定位修改区间…"
        ),
    }

    if has_valid_selection:
        assert selection_start is not None and selection_end is not None
        before_ctx = content[max(0, selection_start - 900) : selection_start]
        after_ctx = content[selection_end : min(len(content), selection_end + 900)]
        system_prompt = (
            "你是 PaperHarness 源码精准改稿智能体。用户已在论文源码中选中了一段文字，并给出了明确的修改指令。\n"
            f"目标期刊/会议风格：{venue}。\n"
            f"{format_lock}\n"
            "要求：\n"
            "1. 仅针对用户选中的文本生成替换结果 `replacement`，使其与前后文无缝衔接；\n"
            "2. 除非用户要求，否则严禁改动未被要求修改的数据、引用键、公式符号和标签；\n"
            "3. 严格只输出一个 ```json ... ``` 代码块：\n"
            '```json\n{"summary": "一句话中文概括改动内容", "replacement": "替换选中区间的完整新文本", "reason": "简短改动说明"}\n```'
        )
        user_prompt = (
            f"用户修改指令：{inst}\n"
            f"{corpus_note}\n\n"
            f"【选区前文参考】\n{before_ctx}\n\n"
            f"【需要修改的选中文本（请完整替换此段）】\n{selected_text}\n\n"
            f"【选区后文参考】\n{after_ctx}"
        )
    else:
        cursor_hint = f"当前光标位于第 {cursor_line} 行附近。\n" if cursor_line else ""
        # Budget guard for extremely long manuscripts
        src_for_prompt = content if len(content) <= 28000 else (content[:22000] + "\n\n... (middle omitted) ...\n\n" + content[-5000:])
        system_prompt = (
            "你是 PaperHarness 源码精准改稿智能体。请根据用户的修改指令，在原论文源码上做最小必要的外科手术式修改（Surgical Edits）。\n"
            f"目标期刊/会议风格：{venue}。\n"
            f"{format_lock}\n"
            "要求：\n"
            "1. `original` 必须从原稿中**一字不差地精确复制**（包含原有 LaTeX/Markdown 符号与标点），且具有足够上下文以唯一匹配；\n"
            "2. 如需新增一段内容，可将 `original` 留空并填写 `insert_after`（精确复制锚点段落末尾）与 `revised`（要新增的段落）；\n"
            "3. 绝不改动用户未提及的章节、数字或引用键；\n"
            "4. 严格只输出一个 ```json ... ``` 代码块：\n"
            "```json\n"
            '{"summary": "一句话中文概括本次修改", "edits": [{"location": "章节/定位", "original": "原稿精确片段", "revised": "修改后片段", "reason": "简短说明"}]}\n'
            "```"
        )
        user_prompt = (
            f"用户修改指令：{inst}\n"
            f"{cursor_hint}"
            f"{corpus_note}\n\n"
            f"=== 当前论文源码 ===\n{src_for_prompt}"
        )

    raw_parts: list[str] = []
    try:
        async for ev in stream_multimodal_events(
            prov,
            chosen_model,
            system_prompt,
            [{"role": "user", "content": user_prompt}],
            temperature=0.2,
            enable_thinking=False,
        ):
            if ev.get("type") == "thinking":
                yield {"type": "thinking", "text": ev.get("text", "")}
            elif ev.get("type") == "text":
                raw_parts.append(ev.get("text", ""))
    except Exception as e:
        yield {"type": "error", "message": f"智能体改稿调用失败：{e}"}
        return

    from backend.services.formula_studio import _extract_json_payload

    parsed = _extract_json_payload("".join(raw_parts))
    if not parsed:
        yield {"type": "error", "message": "智能体返回格式解析失败，请换个说法重试。"}
        return

    if has_valid_selection:
        assert selection_start is not None and selection_end is not None
        replacement = parsed.get("replacement")
        if not isinstance(replacement, str):
            yield {"type": "error", "message": "智能体未返回有效的选区替换文本，请重试。"}
            return
        updated_content = content[:selection_start] + replacement + content[selection_end:]
        summary = str(parsed.get("summary") or "已完成选中源码修改")
        changes = [
            {
                "id": "se-sel-1",
                "location": "选中源码区间",
                "original": selected_text,
                "revised": replacement,
                "reason": str(parsed.get("reason") or summary),
            }
        ]
        yield {
            "type": "result",
            "summary": summary,
            "updated_content": updated_content,
            "applied_count": 1,
            "missed_count": 0,
            "changes": changes,
            "model": chosen_model,
        }
        yield {"type": "done"}
        return

    edits = parsed.get("edits") if isinstance(parsed.get("edits"), list) else []
    if not edits:
        yield {"type": "error", "message": str(parsed.get("summary") or "智能体未生成可应用的修改片段，请更具体地描述要改的位置。")}
        return

    updated_content, applied, missed = _apply_surgical_source_edits(content, edits)
    if not applied:
        yield {
            "type": "error",
            "message": "未能将智能体返回的片段精确匹配回原稿（建议先划选目标段落再发指令）。",
        }
        return

    summary = str(parsed.get("summary") or f"已完成 {len(applied)} 处源码修改")
    yield {
        "type": "result",
        "summary": summary,
        "updated_content": updated_content,
        "applied_count": len(applied),
        "missed_count": missed,
        "changes": applied,
        "model": chosen_model,
    }
    yield {"type": "done"}
