"""Loopback RPC client for the local Chrome MV3 Native Messaging bridge (strictly read-only)."""

from __future__ import annotations

import json
import random
import socket
import time
import urllib.parse
from pathlib import Path
from typing import Any, Dict, Optional

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_ENDPOINT_FILE = REPO_ROOT / "data" / "bridge_endpoint.json"


class BridgeError(RuntimeError):
    """Raised when the Chrome extension bridge is unreachable or returns an error."""


class ChallengeGateError(BridgeError):
    """Raised immediately when LinkedIn presents a login, authwall, checkpoint, or captcha gate."""

    def __init__(self, reason: str, url: str = "") -> None:
        self.reason = reason
        self.url = url
        super().__init__(f"LinkedIn challenge/auth gate detected ({reason}) at {url}")


def validate_linkedin_url(url: str) -> str:
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme != "https" or parsed.netloc.lower() not in {"www.linkedin.com", "linkedin.com"}:
        raise ValueError(f"Only https://www.linkedin.com URLs are permitted, got: {url}")
    return url


class LinkedInBridgeClient:
    """
    Minimal read-only client communicating with `scout/web_adapter/bridge_host.py` over 127.0.0.1.
    Never performs clicks, form submissions, messaging, or private Voyager API requests.
    """

    def __init__(
        self,
        endpoint_file: Path = DEFAULT_ENDPOINT_FILE,
        min_dwell_sec: float = 1.2,
        max_dwell_sec: float = 2.4,
    ) -> None:
        self._endpoint_file = Path(endpoint_file)
        self._min_dwell = min_dwell_sec
        self._max_dwell = max(min_dwell_sec, max_dwell_sec)
        self._rng = random.Random()
        self._tab_id: Optional[int] = None

    def _load_endpoint(self) -> Dict[str, Any]:
        if not self._endpoint_file.exists():
            raise BridgeError(
                f"Bridge endpoint file not found at {self._endpoint_file}. "
                "Ensure Chrome is open with the LinkedIn Read-Only MCP Sensor extension enabled."
            )
        try:
            cfg = json.loads(self._endpoint_file.read_text(encoding="utf-8"))
        except Exception as exc:
            raise BridgeError(f"Failed to read bridge endpoint file: {exc}") from exc
        if not cfg.get("host") or not cfg.get("port") or not cfg.get("auth_token"):
            raise BridgeError("Bridge endpoint file is incomplete.")
        return cfg

    def rpc(self, payload: Dict[str, Any], timeout_sec: float = 25.0) -> Dict[str, Any]:
        cfg = self._load_endpoint()
        req = {
            "auth_token": cfg["auth_token"],
            "timeout_sec": timeout_sec,
            "payload": payload,
        }
        try:
            with socket.create_connection((cfg["host"], int(cfg["port"])), timeout=timeout_sec + 3.0) as sock:
                sock.sendall((json.dumps(req, ensure_ascii=False) + "\n").encode("utf-8"))
                line = sock.makefile("rb").readline(16 * 1024 * 1024)
        except OSError as exc:
            raise BridgeError(
                f"Cannot connect to Chrome extension bridge at {cfg['host']}:{cfg['port']} ({exc}). "
                "Ensure Chrome is running and reload the extension in chrome://extensions if needed."
            ) from exc

        if not line:
            raise BridgeError("Empty response from Chrome extension bridge.")

        resp = json.loads(line.decode("utf-8"))
        if resp.get("challenge_alert"):
            reason = str(resp["challenge_alert"].get("reason", "EXTENSION_CHALLENGE_ALERT"))
            raise ChallengeGateError(reason)
        if not resp.get("ok"):
            err = str(resp.get("error", "UNKNOWN_BRIDGE_ERROR"))
            if "NO_LINKEDIN_TAB_OPEN" in err or "NO_MATCHING_TAB_OPEN" in err:
                self._tab_id = None
            raise BridgeError(f"Extension bridge error: {err}")

        data = resp.get("data")
        if isinstance(data, dict) and data.get("error"):
            raise BridgeError(f"Sensor error: {data['error']}")
        return data if isinstance(data, dict) else {"value": data}

    def dwell(self) -> None:
        time.sleep(self._rng.uniform(self._min_dwell, self._max_dwell))

    def find_tab(self, refresh: bool = False) -> Dict[str, Any]:
        if refresh:
            self._tab_id = None
        info = self.rpc({"type": "FIND_TAB", "tab_id": self._tab_id}, timeout_sec=10.0)
        self._tab_id = int(info["tab_id"])
        return info

    def _ensure_tab_id(self) -> int:
        if self._tab_id is not None:
            return self._tab_id
        return int(self.find_tab()["tab_id"])

    def navigate(self, url: str, settle_ms: int = 2200) -> Dict[str, Any]:
        validate_linkedin_url(url)
        tab_id = self._ensure_tab_id()
        try:
            res = self.rpc(
                {"type": "NAVIGATE_TAB", "tab_id": tab_id, "url": url, "settle_ms": settle_ms},
                timeout_sec=30.0,
            )
        except BridgeError:
            # Retry once with fresh tab lookup in case user closed/reopened the LinkedIn tab
            tab_id = int(self.find_tab(refresh=True)["tab_id"])
            res = self.rpc(
                {"type": "NAVIGATE_TAB", "tab_id": tab_id, "url": url, "settle_ms": settle_ms},
                timeout_sec=30.0,
            )
        self.dwell()
        return res

    def scroll(self, delta_y: int = 950, settle_ms: int = 900) -> Dict[str, Any]:
        tab_id = self._ensure_tab_id()
        res = self.rpc(
            {"type": "SCROLL_CONTAINER", "tab_id": tab_id, "delta_y": delta_y, "settle_ms": settle_ms},
            timeout_sec=15.0,
        )
        return res

    def extract(self, mode: str = "auto", options: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        tab_id = self._ensure_tab_id()
        snap = self.rpc(
            {"type": "EXTRACT_LINKEDIN", "tab_id": tab_id, "mode": mode, "options": options or {}},
            timeout_sec=25.0,
        )
        if snap.get("challenge_detected"):
            raise ChallengeGateError(
                str(snap.get("challenge_reason") or "LINKEDIN_CHALLENGE"),
                str(snap.get("url") or ""),
            )
        return snap

    def navigate_and_extract(
        self,
        url: str,
        mode: str,
        scroll_steps: int = 0,
        scroll_delta_y: int = 950,
        options: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        self.navigate(url)
        for _ in range(max(0, scroll_steps)):
            scroll_res = self.scroll(delta_y=scroll_delta_y, settle_ms=900)
            after = scroll_res.get("after") or {}
            if after.get("at_bottom"):
                break
            time.sleep(self._rng.uniform(0.6, 1.1))
        return self.extract(mode=mode, options=options)
