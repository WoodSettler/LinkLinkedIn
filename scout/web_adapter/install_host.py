#!/usr/bin/env python3
"""Cross-platform Native Messaging Host installer for LinkLinkedIn (Windows / macOS / Linux)."""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import platform
import stat
import sys
from pathlib import Path
from typing import Any, Dict, Optional

ADAPTER_DIR = Path(__file__).resolve().parent
REPO_ROOT = ADAPTER_DIR.parents[1]
MANIFEST_PATH = REPO_ROOT / "extension-mv3" / "manifest.json"
NATIVE_HOST_NAME = "com.local.lead_scout_host"
CHROME_NM_REG_KEY = rf"Software\Google\Chrome\NativeMessagingHosts\{NATIVE_HOST_NAME}"

RSA_2048_SPKI_PREFIX = bytes(
    [
        0x30, 0x82, 0x01, 0x22,
        0x30, 0x0D, 0x06, 0x09, 0x2A, 0x86, 0x48, 0x86, 0xF7, 0x0D, 0x01, 0x01, 0x01, 0x05, 0x00,
        0x03, 0x82, 0x01, 0x0F, 0x00,
        0x30, 0x82, 0x01, 0x0A,
        0x02, 0x82, 0x01, 0x01, 0x00,
    ]
)
RSA_EXPONENT_SUFFIX = bytes([0x02, 0x03, 0x01, 0x00, 0x01])


def derive_extension_id(manifest_path: Path = MANIFEST_PATH) -> str:
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    key_b64 = manifest.get("key", "")
    der = base64.b64decode(key_b64, validate=True)
    if (
        len(der) != 294
        or not der.startswith(RSA_2048_SPKI_PREFIX)
        or not der.endswith(RSA_EXPONENT_SUFFIX)
        or (der[len(RSA_2048_SPKI_PREFIX)] & 0x80) == 0
    ):
        raise ValueError("manifest.json 'key' is not a valid RSA-2048 SPKI DER key")

    digest = hashlib.sha256(der).digest()[:16]
    return "".join(
        chr(ord("a") + ((b >> 4) & 0x0F)) + chr(ord("a") + (b & 0x0F))
        for b in digest
    )


def _windows_python_exe_file() -> Path:
    override = os.environ.get("LINKLINKEDIN_CONFIG_DIR", "").strip()
    if override:
        return Path(override) / "python_exe"
    local_app_data = os.environ.get("LOCALAPPDATA", "").strip()
    base = Path(local_app_data) if local_app_data else (Path.home() / "AppData" / "Local")
    return base / "LinkLinkedIn" / "python_exe"


def _posix_host_manifest_dir() -> Path:
    system = platform.system().lower()
    if system == "darwin":
        return Path.home() / "Library" / "Application Support" / "Google" / "Chrome" / "NativeMessagingHosts"
    return Path.home() / ".config" / "google-chrome" / "NativeMessagingHosts"


def _ensure_posix_launcher(python_exe: Path) -> Path:
    launcher = ADAPTER_DIR / "run_host.sh"
    script = (
        "#!/usr/bin/env bash\n"
        "set -euo pipefail\n"
        f'exec "{python_exe}" -u -B "$(dirname "$0")/bridge_host.py" "$@"\n'
    )
    launcher.write_text(script, encoding="utf-8", newline="\n")
    launcher.chmod(launcher.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return launcher


def stage_host_manifest(
    output_dir: Path,
    python_exe: Optional[Path] = None,
    manifest_path: Path = MANIFEST_PATH,
) -> Dict[str, str]:
    output_dir.mkdir(parents=True, exist_ok=True)
    ext_id = derive_extension_id(manifest_path)
    py_bin = Path(python_exe or sys.executable).resolve()

    if os.name == "nt":
        launcher = ADAPTER_DIR / "run_host.cmd"
        py_cfg_file = _windows_python_exe_file()
        py_cfg_file.parent.mkdir(parents=True, exist_ok=True)
        py_cfg_file.write_text(str(py_bin) + "\n", encoding="utf-8")
        legacy_py_cfg = ADAPTER_DIR / ".python_exe"
        if legacy_py_cfg.exists():
            legacy_py_cfg.unlink()
    else:
        launcher = _ensure_posix_launcher(py_bin)

    host_manifest = {
        "name": NATIVE_HOST_NAME,
        "description": "LinkLinkedIn Read-Only MCP DOM Sensor Bridge",
        "path": str(launcher.resolve()),
        "type": "stdio",
        "allowed_origins": [f"chrome-extension://{ext_id}/"],
    }
    manifest_file = output_dir / f"{NATIVE_HOST_NAME}.json"
    manifest_file.write_text(json.dumps(host_manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return {
        "extension_id": ext_id,
        "host_manifest_path": str(manifest_file.resolve()),
        "launcher_path": str(launcher.resolve()),
        "python_exe": str(py_bin),
    }


def install_native_host(python_exe: Optional[Path] = None) -> Dict[str, str]:
    if os.name == "nt":
        import winreg

        info = stage_host_manifest(ADAPTER_DIR, python_exe=python_exe)
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, CHROME_NM_REG_KEY) as key:
            winreg.SetValueEx(key, "", 0, winreg.REG_SZ, info["host_manifest_path"])
        return info

    target_dir = _posix_host_manifest_dir()
    return stage_host_manifest(target_dir, python_exe=python_exe)


def uninstall_native_host() -> Dict[str, Any]:
    removed_reg = False
    removed_files = []

    if os.name == "nt":
        import winreg

        try:
            winreg.DeleteKey(winreg.HKEY_CURRENT_USER, CHROME_NM_REG_KEY)
            removed_reg = True
        except FileNotFoundError:
            removed_reg = False
        for fp in (
            ADAPTER_DIR / f"{NATIVE_HOST_NAME}.json",
            ADAPTER_DIR / ".python_exe",
            _windows_python_exe_file(),
        ):
            if fp.exists():
                fp.unlink()
                removed_files.append(str(fp))
    else:
        for fp in (_posix_host_manifest_dir() / f"{NATIVE_HOST_NAME}.json", ADAPTER_DIR / "run_host.sh"):
            if fp.exists():
                fp.unlink()
                removed_files.append(str(fp))

    return {"removed_registry_key": removed_reg, "removed_files": removed_files}


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Install or uninstall the LinkLinkedIn Chrome Native Messaging Host")
    parser.add_argument("--python", type=Path, default=None, help="Explicit Python executable path")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--print-id", action="store_true")
    group.add_argument("--install", action="store_true")
    group.add_argument("--uninstall", action="store_true")
    args = parser.parse_args(argv)

    if args.print_id:
        print(derive_extension_id())
        return 0
    if args.install:
        print(json.dumps(install_native_host(python_exe=args.python), indent=2, ensure_ascii=False))
        return 0
    if args.uninstall:
        print(json.dumps(uninstall_native_host(), indent=2, ensure_ascii=False))
        return 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
