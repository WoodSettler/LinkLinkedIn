#!/usr/bin/env python3
"""Chrome Native Messaging Binary Stdio Host <-> Local Loopback Sensor RPC Bridge."""

from __future__ import annotations

import argparse
import json
import os
import secrets
import socket
import struct
import sys
import threading
import time
import uuid
from pathlib import Path
from typing import Any, BinaryIO, Dict, Optional

MAX_INBOUND_BYTES = 16 * 1024 * 1024
MAX_OUTBOUND_BYTES = 1024 * 1024
DEFAULT_ENDPOINT_FILE = Path(__file__).resolve().parents[2] / "data" / "bridge_endpoint.json"


class FramingError(RuntimeError):
    """Raised when Native Messaging length header or payload is malformed."""


def _set_windows_binary_stdio() -> None:
    if os.name == "nt":
        import msvcrt

        for s in (sys.stdin, sys.stdout):
            try:
                msvcrt.setmode(s.fileno(), os.O_BINARY)
            except OSError:
                pass


def read_exact(stream: BinaryIO, n: int) -> bytes:
    buf = bytearray()
    while len(buf) < n:
        chunk = stream.read(n - len(buf))
        if not chunk:
            break
        buf.extend(chunk)
    return bytes(buf)


def read_frame(stream: BinaryIO) -> Optional[Dict[str, Any]]:
    hdr = read_exact(stream, 4)
    if not hdr:
        return None
    if len(hdr) < 4:
        raise FramingError(f"TRUNCATED_HEADER:{len(hdr)}")
    size = struct.unpack("<I", hdr)[0]
    if size == 0 or size > MAX_INBOUND_BYTES:
        raise FramingError(f"INVALID_FRAME_SIZE:{size}")
    body = read_exact(stream, size)
    if len(body) < size:
        raise FramingError(f"TRUNCATED_PAYLOAD:{len(body)}_of_{size}")
    return json.loads(body.decode("utf-8"))


def write_frame(stream: BinaryIO, payload: Dict[str, Any]) -> None:
    raw = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    if len(raw) > MAX_OUTBOUND_BYTES:
        raise FramingError(f"OUTBOUND_TOO_LARGE:{len(raw)}")
    stream.write(struct.pack("<I", len(raw)))
    stream.write(raw)
    stream.flush()


class NativeBridgeBroker:
    """Multiplexes synchronous local RPC calls over Chrome's asynchronous Native Messaging pipe."""

    def __init__(self, out_stream: BinaryIO) -> None:
        self._out = out_stream
        self._write_lock = threading.Lock()
        self._pending: Dict[str, tuple[threading.Event, Dict[str, Any]]] = {}
        self._pending_lock = threading.Lock()
        self.last_challenge: Optional[Dict[str, Any]] = None

    def send_to_extension(self, msg: Dict[str, Any]) -> None:
        with self._write_lock:
            write_frame(self._out, msg)

    def request_extension(self, msg: Dict[str, Any], timeout_sec: float = 5.0) -> Dict[str, Any]:
        if self.last_challenge is not None:
            return {"ok": False, "challenge_alert": self.last_challenge}
        req_id = f"req_{uuid.uuid4().hex[:12]}"
        evt = threading.Event()
        holder: Dict[str, Any] = {}
        with self._pending_lock:
            self._pending[req_id] = (evt, holder)
        try:
            outbound = dict(msg, request_id=req_id)
            self.send_to_extension(outbound)
            if not evt.wait(timeout=timeout_sec):
                return {"ok": False, "error": "EXTENSION_RESPONSE_TIMEOUT"}
            return holder.get("response", {"ok": False, "error": "EMPTY_RESPONSE"})
        finally:
            with self._pending_lock:
                self._pending.pop(req_id, None)

    def on_extension_message(self, msg: Dict[str, Any]) -> None:
        mtype = msg.get("type")
        if mtype == "CHALLENGE_ALERT":
            self.last_challenge = msg.get("payload") or {"reason": "CHALLENGE_SIGNAL"}
            with self._pending_lock:
                for evt, holder in self._pending.values():
                    holder["response"] = {"ok": False, "challenge_alert": self.last_challenge}
                    evt.set()
            self.send_to_extension({"type": "CHALLENGE_ACK", "status": "HALTED_CHALLENGE", "timestamp_ms": int(time.time() * 1000)})
            return

        if mtype == "SENSOR_RESPONSE":
            req_id = msg.get("request_id")
            if isinstance(req_id, str):
                with self._pending_lock:
                    entry = self._pending.get(req_id)
                    if entry:
                        evt, holder = entry
                        holder["response"] = msg
                        evt.set()
            return

        if mtype == "PING":
            self.send_to_extension({"type": "PONG", "timestamp_ms": int(time.time() * 1000)})


def _serve_local_rpc(sock: socket.socket, token: str, broker: NativeBridgeBroker, stop_evt: threading.Event) -> None:
    sock.settimeout(0.5)
    while not stop_evt.is_set():
        try:
            conn, _ = sock.accept()
        except socket.timeout:
            continue
        except OSError:
            break
        with conn:
            conn.settimeout(6.0)
            try:
                raw = conn.makefile("rb").readline(MAX_INBOUND_BYTES)
                if not raw:
                    continue
                req = json.loads(raw.decode("utf-8"))
                if req.get("auth_token") != token:
                    resp = {"ok": False, "error": "UNAUTHORIZED_BRIDGE_TOKEN"}
                elif req.get("cmd") == "CLEAR_CHALLENGE":
                    broker.last_challenge = None
                    resp = {"ok": True}
                else:
                    resp = broker.request_extension(req.get("payload", {}), timeout_sec=float(req.get("timeout_sec", 5.0)))
            except Exception as exc:
                resp = {"ok": False, "error": str(exc)}
            conn.sendall((json.dumps(resp, ensure_ascii=False) + "\n").encode("utf-8"))


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--endpoint-file", type=Path, default=DEFAULT_ENDPOINT_FILE)
    known, _ = parser.parse_known_args(sys.argv[1:] if argv is None else argv)

    _set_windows_binary_stdio()
    broker = NativeBridgeBroker(sys.stdout.buffer)
    stop_evt = threading.Event()
    token = secrets.token_hex(24)

    rpc_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    rpc_sock.bind(("127.0.0.1", 0))
    rpc_sock.listen(8)
    port = rpc_sock.getsockname()[1]

    if known.endpoint_file:
        known.endpoint_file.parent.mkdir(parents=True, exist_ok=True)
        known.endpoint_file.write_text(
            json.dumps({"host": "127.0.0.1", "port": port, "auth_token": token}, indent=2),
            encoding="utf-8",
        )

    rpc_thread = threading.Thread(target=_serve_local_rpc, args=(rpc_sock, token, broker, stop_evt), daemon=True)
    rpc_thread.start()

    try:
        broker.send_to_extension(
            {
                "type": "BRIDGE_READY",
                "status": "READY",
                "rpc_port": port,
                "timestamp_ms": int(time.time() * 1000),
            }
        )
        while True:
            try:
                msg = read_frame(sys.stdin.buffer)
            except FramingError as exc:
                sys.stderr.write(f"[ScoutBridge] FramingError:{exc}\n")
                sys.stderr.flush()
                return 2
            except json.JSONDecodeError as exc:
                broker.send_to_extension({"type": "ERROR_RECEIPT", "detail": f"MALFORMED_JSON:{exc}"})
                continue

            if msg is None:
                return 0
            broker.on_extension_message(msg)
    finally:
        stop_evt.set()
        rpc_sock.close()


if __name__ == "__main__":
    raise SystemExit(main())
