"""本地账户状态持久化（记录已兑换兑换码与当日模块完成度，存放于 configs/ 目录）。"""

from __future__ import annotations

import json
import os
import threading
from pathlib import Path
from typing import Any
from uuid import uuid4

_PROJECT_ROOT = Path(__file__).resolve().parents[2]
_STATE_LOCK = threading.RLock()


def default_state_path(root: Path | None = None) -> Path:
    """返回本地状态文件 ``configs/account_state.json`` 路径。"""
    base = Path(root) if root is not None else _PROJECT_ROOT
    return base / "configs" / "account_state.json"


def read_json_safe(path: Path, default: Any = None) -> Any:
    """容错读取 JSON 文件，损坏或缺失时返回默认值副本。"""
    if not path.is_file():
        return default() if callable(default) else default
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeError, json.JSONDecodeError):
        return default() if callable(default) else default


def write_json_atomic(path: Path, payload: Any) -> None:
    """使用同目录临时文件 + 原子替换写入 JSON，防止崩溃导致配置截断。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_name(f".{path.name}.{os.getpid()}.{uuid4().hex[:8]}.tmp")
    text = json.dumps(payload, ensure_ascii=False, indent=2)
    try:
        tmp_path.write_text(text, encoding="utf-8")
        os.replace(tmp_path, path)
    finally:
        if tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                pass


def load_account_state(root: Path | None = None) -> dict[str, Any]:
    """读取本地账户状态字典。"""
    with _STATE_LOCK:
        data = read_json_safe(default_state_path(root), default=dict)
        return dict(data) if isinstance(data, dict) else {}


def save_account_state(state: dict[str, Any], root: Path | None = None) -> None:
    """原子保存本地账户状态字典。"""
    with _STATE_LOCK:
        write_json_atomic(default_state_path(root), state)


def load_done_redeem_codes(root: Path | None = None) -> set[str]:
    """读取当前账号已兑换过或已确认失效的兑换码集合。"""
    state = load_account_state(root)
    uid = str(state.get("current_uid") or "default")
    accounts = state.get("accounts")
    bucket = accounts.get(uid, {}) if isinstance(accounts, dict) else {}
    done = bucket.get("redeemed_codes", []) if isinstance(bucket, dict) else []
    return {str(c).strip() for c in done if str(c).strip()}


def mark_redeem_code_done(code: str, root: Path | None = None) -> None:
    """将兑换码标记为已完成/终态，避免后续重复提交。"""
    cleaned = str(code or "").strip()
    if not cleaned:
        return
    with _STATE_LOCK:
        state = load_account_state(root)
        uid = str(state.get("current_uid") or "default")
        accounts = state.setdefault("accounts", {})
        if not isinstance(accounts, dict):
            accounts = {}
            state["accounts"] = accounts
        bucket = accounts.setdefault(uid, {})
        if not isinstance(bucket, dict):
            bucket = {}
            accounts[uid] = bucket
        done = bucket.setdefault("redeemed_codes", [])
        if not isinstance(done, list):
            done = []
            bucket["redeemed_codes"] = done
        if cleaned not in done:
            done.append(cleaned)
        save_account_state(state, root)
