"""Local Disk Persistence (Workspaces, Diagrams, Chats) & 3-Layer Auto-Distilling Memory System.

All state is stored cleanly under `local_data/` (strictly gitignored, zero cloud leakage):
  - `local_data/app_state.json`: All imported paper workspaces, saved diagram blueprints, and chat sessions.
  - `local_data/memories.json`: Long-term user research preferences + per-paper structured memory cards.
"""
from __future__ import annotations

import json
import re
import time
import uuid
from pathlib import Path
from typing import Any

from backend.config import DATA_DIR
from backend.services.tex_workspace import set_active_workspace_root

STATE_FILE = DATA_DIR / "app_state.json"
MEMORY_FILE = DATA_DIR / "memories.json"


# ---------- 1. Full App State Persistence (Workspaces + Diagrams + Chats) ----------
def load_app_state() -> dict[str, Any]:
    if not STATE_FILE.exists():
        return {"ok": True, "has_state": False}
    try:
        data = json.loads(STATE_FILE.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            return {"ok": True, "has_state": False}
        # Auto-rebind active LaTeX workspace directory on backend startup if still present on disk
        projects = data.get("projects") or []
        active_pid = data.get("activeProjectId") or ""
        active_proj = next((p for p in projects if p.get("id") == active_pid), None) or (projects[0] if projects else None)
        if active_proj and isinstance(active_proj.get("texWorkspace"), dict):
            rdir = active_proj["texWorkspace"].get("root_dir")
            if rdir and Path(rdir).exists():
                set_active_workspace_root(rdir)
        return {"ok": True, "has_state": True, **data}
    except Exception:
        return {"ok": True, "has_state": False}


def _compact_state(payload: dict[str, Any]) -> dict[str, Any]:
    """Keep state crisp on disk by stripping huge inline base64 previews from old chat turns while keeping text, thinking, tools & blueprints."""
    out = dict(payload)
    sessions = []
    for s in (payload.get("sessions") or [])[:30]:
        msgs = []
        for m in (s.get("messages") or [])[-80:]:
            cm = dict(m)
            # Keep small thumbnails or drop raw base64 images > 180KB to keep app_state.json snappy
            imgs = cm.get("images")
            if isinstance(imgs, list):
                cm["images"] = [im for im in imgs if isinstance(im, str) and len(im) < 180_000][:2]
                if not cm["images"]:
                    cm.pop("images", None)
            if isinstance(cm.get("tools"), list):
                cm["tools"] = [
                    {k: v for k, v in tr.items() if k != "preview_png_b64"}
                    for tr in cm["tools"]
                    if isinstance(tr, dict)
                ]
            msgs.append(cm)
        sessions.append({**s, "messages": msgs})
    out["sessions"] = sessions
    out["savedAt"] = int(time.time() * 1000)
    return out


def save_app_state(payload: dict[str, Any]) -> dict[str, Any]:
    compact = _compact_state(payload)
    tmp = STATE_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(compact, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(STATE_FILE)
    return {"ok": True, "savedAt": compact["savedAt"]}


# ---------- 2. Transparent 3-Layer Research Memory System ----------
def _default_memories() -> dict[str, Any]:
    return {
        "auto_extract": True,
        "user_memories": [],
        "paper_memories": {},
    }


def load_memories() -> dict[str, Any]:
    if not MEMORY_FILE.exists():
        return _default_memories()
    try:
        data = json.loads(MEMORY_FILE.read_text(encoding="utf-8"))
        base = _default_memories()
        if isinstance(data, dict):
            base["auto_extract"] = bool(data.get("auto_extract", True))
            base["user_memories"] = list(data.get("user_memories") or [])
            base["paper_memories"] = dict(data.get("paper_memories") or {})
        return base
    except Exception:
        return _default_memories()


def save_memories(data: dict[str, Any]) -> None:
    tmp = MEMORY_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(MEMORY_FILE)


def _norm_key(text: str) -> str:
    return re.sub(r"[\s，。、；：！？,.!?;:'\"()（）【】\[\]-]+", "", text.lower())


def add_user_memory(
    content: str,
    category: str = "preference",
    source: str = "manual",
) -> dict[str, Any]:
    clean = content.strip()
    if not clean or len(clean) < 3:
        return {"ok": False, "memories": load_memories()}
    data = load_memories()
    nk = _norm_key(clean)
    # Deduplicate near-identical memory items
    for existing in data["user_memories"]:
        ek = _norm_key(str(existing.get("content", "")))
        if ek == nk or (len(nk) >= 8 and (nk in ek or ek in nk)):
            existing["content"] = clean
            existing["category"] = category or existing.get("category", "preference")
            existing["updatedAt"] = int(time.time() * 1000)
            save_memories(data)
            return {"ok": True, "item": existing, "memories": data, "dedup": True}
    item = {
        "id": f"mem-{uuid.uuid4().hex[:8]}",
        "content": clean[:240],
        "category": category or "preference",
        "source": source,
        "updatedAt": int(time.time() * 1000),
    }
    data["user_memories"].insert(0, item)
    data["user_memories"] = data["user_memories"][:45]
    save_memories(data)
    return {"ok": True, "item": item, "memories": data}


def update_user_memory(mem_id: str, content: str, category: str | None = None) -> dict[str, Any]:
    data = load_memories()
    for it in data["user_memories"]:
        if it.get("id") == mem_id:
            it["content"] = content.strip()[:240]
            if category:
                it["category"] = category
            it["updatedAt"] = int(time.time() * 1000)
            break
    save_memories(data)
    return {"ok": True, "memories": data}


def delete_user_memory(mem_id: str) -> dict[str, Any]:
    data = load_memories()
    data["user_memories"] = [it for it in data["user_memories"] if it.get("id") != mem_id]
    save_memories(data)
    return {"ok": True, "memories": data}


def set_memory_auto_extract(enabled: bool) -> dict[str, Any]:
    data = load_memories()
    data["auto_extract"] = bool(enabled)
    save_memories(data)
    return {"ok": True, "memories": data}


def upsert_paper_memory(project_id: str, project_name: str, summary: str) -> dict[str, Any]:
    if not project_id or not summary.strip():
        return {"ok": False, "memories": load_memories()}
    data = load_memories()
    data["paper_memories"][project_id] = {
        "project_id": project_id,
        "name": project_name,
        "summary": summary.strip()[:600],
        "updatedAt": int(time.time() * 1000),
    }
    save_memories(data)
    return {"ok": True, "memories": data}


def delete_paper_memory(project_id: str) -> dict[str, Any]:
    data = load_memories()
    data["paper_memories"].pop(project_id, None)
    save_memories(data)
    return {"ok": True, "memories": data}


def format_memories_for_prompt(active_project_id: str = "", referenced_ids: list[str] | None = None) -> str:
    data = load_memories()
    lines: list[str] = []
    um = data.get("user_memories") or []
    if um:
        lines.append("User Long-Term Research & Writing Preferences (Persisted Memory):")
        for it in um[:18]:
            lines.append(f"- [{it.get('category', 'preference')}] {it.get('content', '')}")
    pm = data.get("paper_memories") or {}
    wanted = list(dict.fromkeys(([active_project_id] if active_project_id else []) + list(referenced_ids or [])))
    paper_lines = []
    for pid in wanted:
        entry = pm.get(pid)
        if entry and entry.get("summary"):
            paper_lines.append(f"- @{entry.get('name', pid)}: {entry['summary']}")
    if paper_lines:
        lines.append("Persisted Paper Memory Notes:")
        lines.extend(paper_lines)
    return ("\n".join(lines) + "\n") if lines else ""


async def auto_distill_memories(
    user_text: str,
    assistant_text: str,
    active_project_id: str = "",
    active_project_name: str = "",
) -> list[dict[str, Any]]:
    """Lightweight post-turn memory distiller: extracts ONLY durable preferences/facts (ignores greetings & chitchat)."""
    from backend.services.llm_gateway import complete_llm_text

    data = load_memories()
    if not data.get("auto_extract", True):
        return []
    u_clean = (user_text or "").strip()
    if len(u_clean) < 10:
        return []
    # Skip obvious pure greetings/pings
    if re.fullmatch(r"(你好|您好|hi|hello|在吗|测试|test|谢谢|ok|好的)[!！?？。. ]*", u_clean, re.I):
        return []

    existing_preview = "\n".join(f"- {it['content']}" for it in (data.get("user_memories") or [])[:15])
    sys_p = (
        "You are a strict, minimalist research-memory extractor for an academic writing assistant.\n"
        "From the user's latest turn, extract ONLY durable, reusable facts worth remembering across future sessions:\n"
        "- Research field / target venue / writing & translation style rules\n"
        "- Terminology preferences (keep English vs Chinese)\n"
        "- Visual/diagram/color preferences\n"
        "- Key stable facts about the user's paper (method name, main metric, core contribution)\n\n"
        "DO NOT extract greetings, one-off questions, temporary edits, or anything already covered in Existing Memories.\n"
        "Output ONLY a JSON object: {\"user_memories\": [{\"category\": \"preference|terminology|style|research\", \"content\": \"concise Chinese <=45 chars\"}], \"paper_note\": \"optional <=120 chars summary about the active paper or empty string\"}.\n"
        "If nothing durable should be remembered, return {\"user_memories\": [], \"paper_note\": \"\"}."
    )
    user_p = (
        f"Existing Memories:\n{existing_preview or '(none)'}\n\n"
        f"Active Paper: {active_project_name or '(none)'}\n"
        f"User Said:\n{u_clean[:900]}\n\n"
        f"Assistant Replied (excerpt):\n{(assistant_text or '')[:700]}"
    )
    try:
        raw = await complete_llm_text(sys_p, user_p, role="writing", temperature=0.1)
        if not raw:
            return []
        m = re.search(r"\{[\s\S]*\}", raw)
        if not m:
            return []
        obj = json.loads(m.group(0))
        added: list[dict[str, Any]] = []
        for it in (obj.get("user_memories") or [])[:2]:
            if isinstance(it, dict) and str(it.get("content") or "").strip():
                res = add_user_memory(
                    content=str(it["content"]).strip(),
                    category=str(it.get("category") or "preference"),
                    source="auto",
                )
                if res.get("ok") and not res.get("dedup") and res.get("item"):
                    added.append(res["item"])
        pnote = str(obj.get("paper_note") or "").strip()
        if pnote and active_project_id:
            upsert_paper_memory(active_project_id, active_project_name or "Paper", pnote)
        return added
    except Exception:
        return []
