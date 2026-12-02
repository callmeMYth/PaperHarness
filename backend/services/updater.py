"""GitHub Release Checker & Lightweight Incremental Hot-Patch Updater (~1.5 MB instead of 327 MB EXE).

How it works for BOTH portable `.exe` and source `.bat` installations:
  1. Checks `https://api.github.com/repos/callmeMYth/PaperHarness/releases/latest`.
  2. Compares semantic versions (`APP_VERSION` vs latest tag).
  3. Downloads the tiny `PaperHarness_patch.zip` (~1.5 MB containing `backend/` + `frontend/dist/`),
     with automatic mirror fallback for users on mainland China networks.
  4. Extracts cleanly into `local_data/app_patch/` (backing up the previous patch to `app_patch_backup/`
     for 1-click rollback). `launch_desktop.py` loads `local_data/app_patch/` with #1 priority on restart!
"""
from __future__ import annotations

import io
import json
import os
import re
import shutil
import subprocess
import sys
import time
import zipfile
from pathlib import Path
from typing import Any

import httpx

from backend.config import APP_DIR, DATA_DIR
from backend.version import APP_VERSION, GITHUB_REPO

PATCH_DIR = DATA_DIR / "app_patch"
PATCH_BACKUP_DIR = DATA_DIR / "app_patch_backup"
PATCH_META_FILE = PATCH_DIR / "patch_meta.json"

_MIRROR_PREFIXES = [
    "",  # Direct GitHub first
    "https://ghfast.top/",
    "https://gh-proxy.com/",
]


def _parse_ver(v: str) -> tuple[int, ...]:
    nums = [int(x) for x in re.findall(r"\d+", str(v or "0"))]
    while len(nums) < 3:
        nums.append(0)
    return tuple(nums[:4])


def get_version_info() -> dict[str, Any]:
    patch_meta = {}
    if PATCH_META_FILE.exists():
        try:
            patch_meta = json.loads(PATCH_META_FILE.read_text(encoding="utf-8"))
        except Exception:
            patch_meta = {}
    return {
        "current_version": patch_meta.get("version") or APP_VERSION,
        "base_version": APP_VERSION,
        "patch_active": (PATCH_DIR / "backend").exists() or (PATCH_DIR / "frontend" / "dist" / "index.html").exists(),
        "has_backup": PATCH_BACKUP_DIR.exists(),
        "repo": GITHUB_REPO,
        "is_frozen": bool(getattr(sys, "frozen", False)),
    }


async def check_github_update() -> dict[str, Any]:
    info = get_version_info()
    cur = info["current_version"]
    api_url = f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest"
    headers = {"Accept": "application/vnd.github+json", "User-Agent": f"PaperHarness/{cur}"}
    rel: dict[str, Any] | None = None
    last_err = ""
    try:
        async with httpx.AsyncClient(timeout=12.0, follow_redirects=True) as client:
            r = await client.get(api_url, headers=headers)
            if r.status_code == 404:
                return {"ok": True, "has_update": False, "current_version": cur, "latest_version": cur, "note": "仓库暂无 Release 版本"}
            if r.status_code < 400:
                rel = r.json()
            else:
                last_err = f"GitHub API HTTP {r.status_code}"

            # Fallback when api.github.com is rate-limited (HTTP 403/429): use GitHub web latest endpoint (no API rate limit)
            if rel is None:
                web_url = f"https://github.com/{GITHUB_REPO}/releases/latest"
                r2 = await client.get(web_url, headers={"Accept": "application/json", "User-Agent": f"PaperHarness/{cur}"})
                raw_tag = ""
                if r2.status_code == 200:
                    try:
                        j2 = r2.json()
                        raw_tag = str(j2.get("tag_name") or "").strip()
                    except Exception:
                        pass
                if not raw_tag:
                    m_tag = re.search(r"/releases/tag/([^/?#]+)", str(r2.url))
                    if m_tag:
                        raw_tag = m_tag.group(1)
                if not raw_tag:
                    return {"ok": False, "error": last_err or f"检查更新失败（HTTP {r2.status_code}）", "current_version": cur}
                patch_dl = f"https://github.com/{GITHUB_REPO}/releases/download/{raw_tag}/PaperHarness_patch.zip"
                full_dl = f"https://github.com/{GITHUB_REPO}/releases/download/{raw_tag}/PaperHarness_Windows_x64.zip"
                patch_size = 0
                has_patch = False
                try:
                    hr = await client.head(patch_dl, headers={"User-Agent": f"PaperHarness/{cur}"})
                    if hr.status_code == 200:
                        has_patch = True
                        patch_size = int(hr.headers.get("content-length") or 0)
                except Exception:
                    pass
                latest_tag = raw_tag.lstrip("vV").strip() or cur
                return {
                    "ok": True,
                    "has_update": _parse_ver(latest_tag) > _parse_ver(cur),
                    "current_version": cur,
                    "latest_version": latest_tag,
                    "release_name": raw_tag,
                    "release_url": f"https://github.com/{GITHUB_REPO}/releases/tag/{raw_tag}",
                    "published_at": "",
                    "notes": "",
                    "requires_full": False,
                    "patch_url": patch_dl if has_patch else "",
                    "patch_size_mb": round(patch_size / (1024 * 1024), 2) if patch_size else 0,
                    "full_url": full_dl,
                    "full_size_mb": 0,
                }
    except Exception as e:
        return {"ok": False, "error": f"检查更新失败：{e}", "current_version": cur}

    latest_tag = str(rel.get("tag_name") or "").lstrip("vV").strip() or cur
    has_update = _parse_ver(latest_tag) > _parse_ver(cur)
    assets = rel.get("assets") or []
    patch_asset = next((a for a in assets if "patch" in str(a.get("name", "")).lower() and str(a.get("name", "")).lower().endswith(".zip")), None)
    full_asset = next((a for a in assets if "windows" in str(a.get("name", "")).lower() and str(a.get("name", "")).lower().endswith(".zip")), None)
    notes = str(rel.get("body") or "").strip()
    requires_full = "[REQUIRES_FULL_EXE]" in notes.upper()

    return {
        "ok": True,
        "has_update": has_update,
        "current_version": cur,
        "latest_version": latest_tag,
        "release_name": rel.get("name") or f"v{latest_tag}",
        "release_url": rel.get("html_url") or f"https://github.com/{GITHUB_REPO}/releases",
        "published_at": rel.get("published_at") or "",
        "notes": notes[:1500],
        "requires_full": requires_full,
        "patch_url": patch_asset.get("browser_download_url") if patch_asset else "",
        "patch_size_mb": round(float(patch_asset.get("size", 0)) / (1024 * 1024), 2) if patch_asset else 0,
        "full_url": full_asset.get("browser_download_url") if full_asset else "",
        "full_size_mb": round(float(full_asset.get("size", 0)) / (1024 * 1024), 1) if full_asset else 0,
    }


async def apply_hot_patch(patch_url: str, target_version: str) -> dict[str, Any]:
    if not patch_url.strip():
        return {"ok": False, "error": "该 Release 未包含增量热更新包 (PaperHarness_patch.zip)，请前往 Releases 下载完整版。"}

    raw_bytes: bytes | None = None
    used_source = ""
    last_err = ""
    async with httpx.AsyncClient(timeout=45.0, follow_redirects=True) as client:
        for pref in _MIRROR_PREFIXES:
            url = f"{pref}{patch_url}" if pref else patch_url
            try:
                r = await client.get(url, headers={"User-Agent": "PaperHarness-Updater"})
                if r.status_code == 200 and len(r.content) > 2000:
                    raw_bytes = r.content
                    used_source = pref or "GitHub Direct"
                    break
                last_err = f"HTTP {r.status_code}"
            except Exception as e:
                last_err = str(e)

    if not raw_bytes:
        return {"ok": False, "error": f"增量补丁下载失败（已尝试直连与镜像加速）：{last_err}"}

    # Validate zip integrity before touching local_data/app_patch
    try:
        zf = zipfile.ZipFile(io.BytesIO(raw_bytes), "r")
        names = zf.namelist()
        has_valid = any(n.startswith("backend/") or n.startswith("frontend/dist/") for n in names)
        if not has_valid:
            return {"ok": False, "error": "补丁包结构校验失败：缺少 backend/ 或 frontend/dist/"}
    except Exception as e:
        return {"ok": False, "error": f"补丁包损坏：{e}"}

    stage_dir = DATA_DIR / f"_patch_stage_{int(time.time())}"
    stage_dir.mkdir(parents=True, exist_ok=True)
    try:
        with zf:
            for info in zf.infolist():
                if info.is_dir():
                    continue
                parts = [p for p in Path(info.filename).parts if p not in ("", ".", "..")]
                if not parts:
                    continue
                # Safety guard: NEVER touch local_data or settings.json
                if parts[0] == "local_data" or parts[-1] == "settings.json":
                    continue
                out_path = stage_dir.joinpath(*parts)
                out_path.parent.mkdir(parents=True, exist_ok=True)
                out_path.write_bytes(zf.read(info))

        (stage_dir / "patch_meta.json").write_text(
            json.dumps({"version": target_version, "applied_at": int(time.time() * 1000), "source": used_source}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

        # Rotate previous patch into backup for instant rollback
        if PATCH_DIR.exists():
            if PATCH_BACKUP_DIR.exists():
                shutil.rmtree(PATCH_BACKUP_DIR, ignore_errors=True)
            PATCH_DIR.rename(PATCH_BACKUP_DIR)
        stage_dir.rename(PATCH_DIR)
    except Exception as e:
        shutil.rmtree(stage_dir, ignore_errors=True)
        return {"ok": False, "error": f"安装增量补丁失败：{e}"}

    return {
        "ok": True,
        "version": target_version,
        "size_mb": round(len(raw_bytes) / (1024 * 1024), 2),
        "source": used_source,
        "needs_restart": True,
    }


def rollback_hot_patch() -> dict[str, Any]:
    if PATCH_DIR.exists():
        shutil.rmtree(PATCH_DIR, ignore_errors=True)
    if PATCH_BACKUP_DIR.exists():
        PATCH_BACKUP_DIR.rename(PATCH_DIR)
        return {"ok": True, "note": "已回滚到上一版本补丁，重启软件后生效。"}
    return {"ok": True, "note": "已还原至初始内置版本，重启软件后生效。"}


def trigger_self_restart() -> dict[str, Any]:
    """Spawn a fresh PaperHarness instance and schedule graceful exit of the current process."""
    import threading

    def _spawn_and_exit() -> None:
        time.sleep(0.6)
        try:
            if getattr(sys, "frozen", False):
                subprocess.Popen([sys.executable, *sys.argv[1:]], cwd=str(APP_DIR))
            else:
                subprocess.Popen([sys.executable, str(APP_DIR / "launch_desktop.py"), *sys.argv[1:]], cwd=str(APP_DIR))
        except Exception:
            pass
        os._exit(0)

    threading.Thread(target=_spawn_and_exit, daemon=True).start()
    return {"ok": True, "restarting": True}
