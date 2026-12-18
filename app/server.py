#!/usr/bin/env python3
"""Small loopback-only native fnOS Docker container manager."""
from __future__ import annotations

import json
import os
import socket
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlparse

ROOT = Path(os.environ.get("TRIM_PKGVAR", Path(__file__).parent / "var"))
WWW = Path(__file__).parent / "www"
SOCKET_PATH = os.environ.get("DOCKER_SOCKET", "/var/run/docker.sock")
PORT = int(os.environ.get("DOCKERMANAGER_PORT", "29879"))
ROOT.mkdir(parents=True, exist_ok=True)
NOTES_PATH = ROOT / "notes.json"
LOCK = threading.Lock()
MAX_BODY = 8192


def docker_request(method: str, path: str):
    """Call only the required Docker Engine API endpoints over the local socket."""
    sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    sock.settimeout(8)
    try:
        sock.connect(SOCKET_PATH)
        request = f"{method} {path} HTTP/1.1\r\nHost: localhost\r\nConnection: close\r\n\r\n"
        sock.sendall(request.encode("ascii"))
        chunks = []
        # The Engine's list and control responses are small; cap reads so a
        # malformed daemon response cannot grow memory without bound.
        total = 0
        while True:
            chunk = sock.recv(65536)
            if not chunk:
                break
            total += len(chunk)
            if total > 8 * 1024 * 1024:
                raise RuntimeError("Docker 响应过大")
            chunks.append(chunk)
        raw = b"".join(chunks)
    finally:
        sock.close()
    head, _, body = raw.partition(b"\r\n\r\n")
    status_line = head.split(b"\r\n", 1)[0].decode("latin1")
    try:
        status = int(status_line.split()[1])
    except (IndexError, ValueError):
        raise RuntimeError("Docker 返回了无效响应")
    if status < 200 or status >= 300:
        detail = body.decode("utf-8", "replace")[:500]
        raise RuntimeError(f"Docker API 错误 ({status}): {detail}")
    return json.loads(body) if body else None


def load_notes() -> dict:
    try:
        data = json.loads(NOTES_PATH.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def save_notes(notes: dict) -> None:
    temp = NOTES_PATH.with_suffix(".tmp")
    temp.write_text(json.dumps(notes, ensure_ascii=False, indent=2), encoding="utf-8")
    os.chmod(temp, 0o600)
    temp.replace(NOTES_PATH)


def container_rows() -> list[dict]:
    items = docker_request("GET", "/containers/json?all=1") or []
    notes = load_notes()
    rows = []
    for item in items:
        cid = item.get("Id", "")
        names = item.get("Names") or []
        name = names[0].lstrip("/") if names else cid[:12]
        image = item.get("Image", "")
        labels = item.get("Labels") or {}
        # Persist notes by stable Compose project/service labels where possible.
        key = f"compose:{labels.get('com.docker.compose.project','')}:{labels.get('com.docker.compose.service','')}" if labels.get("com.docker.compose.project") else f"name:{name}"
        note = notes.get(key, notes.get(f"id:{cid}", ""))
        ports = []
        for port in item.get("Ports", []):
            private = port.get("PrivatePort")
            public = port.get("PublicPort")
            proto = port.get("Type", "tcp")
            published = f"{public} → " if public else ""
            ports.append(f"{published}{private}/{proto}")
        rows.append({
            "id": cid,
            "name": name,
            "image": image,
            "state": item.get("State", "unknown"),
            "status": item.get("Status", ""),
            "created": item.get("Created", 0),
            "ports": ports,
            "note": note,
            "key": key,
        })
    return sorted(rows, key=lambda row: (row["state"] != "running", row["name"].lower()))


class Handler(BaseHTTPRequestHandler):
    server_version = "FnOSDockerManager/1.0"

    def log_message(self, fmt, *args):
        return

    def send_json(self, data, status=200):
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = urlparse(self.path).path
        if path == "/api/containers":
            try:
                self.send_json({"containers": container_rows()})
            except (OSError, RuntimeError, json.JSONDecodeError) as exc:
                self.send_json({"error": str(exc)}, 502)
            return
        if path == "/api/health":
            self.send_json({"ok": True})
            return
        if path == "/" or path == "/index.html":
            file_path = WWW / "index.html"
            content_type = "text/html; charset=utf-8"
        elif path == "/app.js":
            file_path = WWW / "app.js"
            content_type = "text/javascript; charset=utf-8"
        elif path == "/style.css":
            file_path = WWW / "style.css"
            content_type = "text/css; charset=utf-8"
        else:
            self.send_error(404)
            return
        try:
            body = file_path.read_bytes()
        except OSError:
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        path = urlparse(self.path).path
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if length < 0 or length > MAX_BODY:
                self.send_json({"error": "请求内容过大"}, 413)
                return
            payload = json.loads(self.rfile.read(length) or b"{}")
            if path == "/api/note":
                key = payload.get("key")
                note = payload.get("note")
                if not isinstance(key, str) or not key.startswith(("name:", "compose:")) or len(key) > 512:
                    self.send_json({"error": "容器标识无效"}, 400)
                    return
                if not isinstance(note, str) or len(note) > 500:
                    self.send_json({"error": "备注最多 500 个字符"}, 400)
                    return
                with LOCK:
                    notes = load_notes()
                    if note.strip():
                        notes[key] = note.strip()
                    else:
                        notes.pop(key, None)
                    save_notes(notes)
                self.send_json({"ok": True})
                return
            if path.startswith("/api/container/"):
                parts = path.strip("/").split("/")
                if len(parts) != 4 or parts[0:2] != ["api", "container"]:
                    self.send_json({"error": "请求无效"}, 404)
                    return
                cid = unquote(parts[2])
                action = parts[3]
                if not cid or any(c not in "0123456789abcdef" for c in cid.lower()) or len(cid) < 12 or action not in ("start", "stop", "restart"):
                    self.send_json({"error": "容器或操作无效"}, 400)
                    return
                try:
                    docker_request("POST", f"/containers/{cid}/{action}")
                except RuntimeError as exc:
                    # Docker returns 304 when the requested state already holds.
                    if "(304)" not in str(exc):
                        raise
                self.send_json({"ok": True})
                return
            self.send_json({"error": "未找到接口"}, 404)
        except (ValueError, OSError, RuntimeError, json.JSONDecodeError) as exc:
            self.send_json({"error": str(exc)}, 502)


class LocalServer(ThreadingHTTPServer):
    allow_reuse_address = True


if __name__ == "__main__":
    httpd = LocalServer(("127.0.0.1", PORT), Handler)
    httpd.serve_forever()
