#!/usr/bin/env python3
"""Zero-dependency real-time chat server with passwordless test sign-in and Wi-Fi LAN hosting."""

from __future__ import annotations

import json
import mimetypes
import os
import queue
import secrets
import shutil
import socket
import sqlite3
import ssl
import subprocess
import sys
import threading
import time
from datetime import datetime, timezone
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

BASE_DIR = Path(__file__).resolve().parent
PUBLIC_DIR = BASE_DIR / "public"
DEFAULT_DB_PATH = BASE_DIR / "chat.db"
GROUP_ROOM_ID = "everyone"
DEFAULT_MDNS_HOST = "a8chating.local"
ADMIN_USERNAME = "shayaan.shan66472.gameing"
ADMIN_PASSWORD = "2442"

TEST_USERS = [
    {
        "username": "nishmal.yu.m",
        "display_name": "Nishmal",
        "avatar_color": "#6366f1",
    },
    {
        "username": "shayaan.shan66472.gameing",
        "display_name": "Shayaan",
        "avatar_color": "#10b981",
    },
    {
        "username": "ik sangeesh",
        "display_name": "IK Sangeesh",
        "avatar_color": "#f59e0b",
    },
    {
        "username": "i k rangeesh",
        "display_name": "I K Rangeesh",
        "avatar_color": "#ec4899",
    },
    {
        "username": "k. jeya lakshmi",
        "display_name": "K. Jeya Lakshmi",
        "avatar_color": "#8b5cf6",
    },
    {
        "username": "kanaga rasu rasu",
        "display_name": "Kanaga Rasu Rasu",
        "avatar_color": "#06b6d4",
    },
]
TEST_USER_MAP = {u["username"]: u for u in TEST_USERS}
TEST_USER_LOWER_MAP = {u["username"].lower(): u for u in TEST_USERS}


def get_lan_ips() -> list[str]:
    """Return non-loopback IPv4 addresses for accessing this server on local Wi-Fi."""
    ips: list[str] = []
    seen: set[str] = set()

    def add_ip(ip: str) -> None:
        if ip and not ip.startswith("127.") and ip != "0.0.0.0" and ip not in seen:
            seen.add(ip)
            ips.append(ip)

    # Primary outbound interface IP (no packets are actually sent on UDP connect)
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.settimeout(0.5)
        sock.connect(("8.8.8.8", 80))
        add_ip(sock.getsockname()[0])
        sock.close()
    except OSError:
        pass

    # Fallback: hostname resolution
    try:
        _, _, host_ips = socket.gethostbyname_ex(socket.gethostname())
        for ip in host_ips:
            add_ip(ip)
    except OSError:
        pass

    return ips


class ChatState:
    """Thread-safe persistence, session tracking, and SSE pub/sub state."""

    def __init__(self, db_path: Path):
        self.db_path = Path(db_path)
        self._db_lock = threading.Lock()
        self._sessions_lock = threading.Lock()
        self._subs_lock = threading.Lock()
        self._sessions: dict[str, str] = {}
        self._subscribers: dict[str, tuple[str, queue.Queue]] = {}
        self.muted_users: set[str] = set()
        self.pinned_message: dict | None = None
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._db_lock:
            conn = self._connect()
            try:
                conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS messages (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        sender TEXT NOT NULL,
                        recipient TEXT NOT NULL,
                        body TEXT NOT NULL,
                        created_at TEXT NOT NULL
                    )
                    """
                )
                conn.commit()
            finally:
                conn.close()

    def authenticate(self, username: str) -> dict | None:
        normalized = " ".join(username.strip().split()).lower()
        user = TEST_USER_LOWER_MAP.get(normalized)
        if not user:
            return None
        token = secrets.token_urlsafe(32)
        with self._sessions_lock:
            self._sessions[token] = user["username"]
        return {"token": token, "user": user}

    def get_user_for_token(self, token: str | None) -> dict | None:
        if not token:
            return None
        with self._sessions_lock:
            username = self._sessions.get(token)
        if not username:
            return None
        return TEST_USER_MAP.get(username)

    def logout(self, token: str) -> None:
        with self._sessions_lock:
            username = self._sessions.pop(token, None)
        if username:
            self.broadcast({"type": "presence", "users": self.get_users_with_status()})

    def get_online_usernames(self) -> set[str]:
        with self._subs_lock:
            return {uname for uname, _ in self._subscribers.values()}

    def get_users_with_status(self) -> list[dict]:
        online = self.get_online_usernames()
        return [{**u, "online": u["username"] in online} for u in TEST_USERS]

    def get_messages(self, user_a: str, peer: str | None = None) -> list[dict]:
        with self._db_lock:
            conn = self._connect()
            try:
                if peer == GROUP_ROOM_ID:
                    rows = conn.execute(
                        """
                        SELECT id, sender, recipient, body, created_at
                        FROM messages
                        WHERE recipient = ?
                        ORDER BY id ASC
                        """,
                        (GROUP_ROOM_ID,),
                    ).fetchall()
                elif peer:
                    rows = conn.execute(
                        """
                        SELECT id, sender, recipient, body, created_at
                        FROM messages
                        WHERE (sender = ? AND recipient = ?)
                           OR (sender = ? AND recipient = ?)
                        ORDER BY id ASC
                        """,
                        (user_a, peer, peer, user_a),
                    ).fetchall()
                else:
                    rows = conn.execute(
                        """
                        SELECT id, sender, recipient, body, created_at
                        FROM messages
                        WHERE sender = ? OR recipient = ? OR recipient = ?
                        ORDER BY id ASC
                        """,
                        (user_a, user_a, GROUP_ROOM_ID),
                    ).fetchall()
                return [dict(row) for row in rows]
            finally:
                conn.close()

    def add_message(self, sender: str, recipient: str, body: str) -> dict:
        created_at = datetime.now(timezone.utc).isoformat()
        with self._db_lock:
            conn = self._connect()
            try:
                cur = conn.execute(
                    """
                    INSERT INTO messages (sender, recipient, body, created_at)
                    VALUES (?, ?, ?, ?)
                    """,
                    (sender, recipient, body, created_at),
                )
                conn.commit()
                msg_id = cur.lastrowid
            finally:
                conn.close()
        message = {
            "id": msg_id,
            "sender": sender,
            "recipient": recipient,
            "body": body,
            "created_at": created_at,
        }
        targets = None if recipient == GROUP_ROOM_ID else {sender, recipient}
        self.broadcast({"type": "message", "message": message}, target_users=targets)
        return message

    def subscribe(self, username: str) -> tuple[str, queue.Queue]:
        sub_id = secrets.token_hex(12)
        q: queue.Queue = queue.Queue(maxsize=100)
        with self._subs_lock:
            self._subscribers[sub_id] = (username, q)
        self.broadcast({"type": "presence", "users": self.get_users_with_status()})
        return sub_id, q

    def unsubscribe(self, sub_id: str) -> None:
        with self._subs_lock:
            removed = self._subscribers.pop(sub_id, None)
        if removed:
            self.broadcast({"type": "presence", "users": self.get_users_with_status()})

    def broadcast(self, event: dict, target_users: set[str] | None = None) -> None:
        payload = json.dumps(event)
        with self._subs_lock:
            subscribers = list(self._subscribers.items())
        for _, (username, q) in subscribers:
            if target_users is not None and username not in target_users:
                continue
            try:
                q.put_nowait(payload)
            except queue.Full:
                pass


def make_handler(state: ChatState, server_port: int, mdns_host: str | None = None):
    class ChatRequestHandler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, format: str, *args) -> None:
            return

        def _send_json(self, status: int, data: dict | list) -> None:
            body = json.dumps(data).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _read_json_body(self) -> dict | None:
            try:
                length = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                return None
            if length <= 0 or length > 65536:
                return None
            raw = self.rfile.read(length)
            try:
                parsed = json.loads(raw.decode("utf-8"))
                return parsed if isinstance(parsed, dict) else None
            except (UnicodeDecodeError, json.JSONDecodeError):
                return None

        def _extract_token(self, query: dict[str, list[str]]) -> str | None:
            auth = self.headers.get("Authorization", "")
            if auth.startswith("Bearer "):
                return auth[len("Bearer "):].strip()
            tokens = query.get("token")
            if tokens:
                return tokens[0].strip()
            return None

        def _require_auth(self, query: dict[str, list[str]]) -> tuple[dict, str] | None:
            token = self._extract_token(query)
            user = state.get_user_for_token(token)
            if not user or not token:
                self._send_json(HTTPStatus.UNAUTHORIZED, {"error": "Authentication required"})
                return None
            return user, token

        def _serve_static(self, rel_path: str) -> None:
            if rel_path in ("", "/"):
                rel_path = "/index.html"
            candidate = (PUBLIC_DIR / rel_path.lstrip("/")).resolve()
            if not str(candidate).startswith(str(PUBLIC_DIR.resolve())) or not candidate.is_file():
                self._send_json(HTTPStatus.NOT_FOUND, {"error": "Not found"})
                return
            mime, _ = mimetypes.guess_type(str(candidate))
            content = candidate.read_bytes()
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", f"{mime or 'application/octet-stream'}; charset=utf-8")
            self.send_header("Content-Length", str(len(content)))
            self.end_headers()
            self.wfile.write(content)

        def do_GET(self) -> None:
            parsed = urlparse(self.path)
            query = parse_qs(parsed.query)

            if parsed.path == "/api/users":
                self._send_json(HTTPStatus.OK, {"users": state.get_users_with_status()})
                return

            if parsed.path == "/api/network":
                actual_port = self.server.server_address[1] or server_port
                lan_urls = [f"http://{ip}:{actual_port}" for ip in get_lan_ips()]
                active_mdns = getattr(self.server, "mdns_host", mdns_host)
                if active_mdns:
                    lan_urls.insert(0, f"http://{active_mdns}:{actual_port}")
                self._send_json(
                    HTTPStatus.OK,
                    {
                        "port": actual_port,
                        "mdns_host": active_mdns,
                        "lan_urls": lan_urls,
                        "local_url": f"http://127.0.0.1:{actual_port}",
                    },
                )
                return

            if parsed.path == "/api/me":
                auth = self._require_auth(query)
                if not auth:
                    return
                user, _ = auth
                self._send_json(HTTPStatus.OK, {"user": user})
                return

            if parsed.path == "/api/messages":
                auth = self._require_auth(query)
                if not auth:
                    return
                user, _ = auth
                peer = query.get("with", [None])[0]
                if peer and peer != GROUP_ROOM_ID and peer not in TEST_USER_MAP:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Unknown user"})
                    return
                messages = state.get_messages(user["username"], peer)
                self._send_json(HTTPStatus.OK, {"messages": messages})
                return

            if parsed.path == "/api/events":
                auth = self._require_auth(query)
                if not auth:
                    return
                user, _ = auth
                self._handle_sse(user["username"])
                return

            self._serve_static(parsed.path)

        def do_POST(self) -> None:
            parsed = urlparse(self.path)
            query = parse_qs(parsed.query)

            if parsed.path == "/api/login":
                body = self._read_json_body()
                if not body or not isinstance(body.get("username"), str):
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Username is required"})
                    return
                uname = body["username"].strip().lower()
                if uname == ADMIN_USERNAME:
                    if body.get("password") != ADMIN_PASSWORD:
                        self._send_json(
                            HTTPStatus.UNAUTHORIZED,
                            {"error": "Password required for shayaan.shan66472.gameing", "requires_password": True},
                        )
                        return
                session = state.authenticate(body["username"])
                if not session:
                    self._send_json(
                        HTTPStatus.UNAUTHORIZED,
                        {
                            "error": (
                                "Unknown test user. Allowed users: "
                                + ", ".join(u["username"] for u in TEST_USERS)
                            )
                        },
                    )
                    return
                session["user"]["is_admin"] = session["user"]["username"] == ADMIN_USERNAME
                session["muted_users"] = sorted(state.muted_users)
                session["pinned_message"] = state.pinned_message
                self._send_json(HTTPStatus.OK, session)
                return

            if parsed.path == "/api/logout":
                auth = self._require_auth(query)
                if not auth:
                    return
                _, token = auth
                state.logout(token)
                self._send_json(HTTPStatus.OK, {"ok": True})
                return

            if parsed.path.startswith("/api/admin/"):
                auth = self._require_auth(query)
                if not auth:
                    return
                user, _ = auth
                if user["username"] != ADMIN_USERNAME:
                    self._send_json(HTTPStatus.FORBIDDEN, {"error": "Admin access required"})
                    return
                body = self._read_json_body() or {}

                if parsed.path == "/api/admin/delete_all":
                    with state._db_lock:
                        conn = state._connect()
                        conn.execute("DELETE FROM messages")
                        conn.commit()
                        conn.close()
                    state.pinned_message = None
                    state.broadcast({"type": "messages_cleared"})
                    self._send_json(HTTPStatus.OK, {"ok": True})
                    return

                if parsed.path == "/api/admin/mute":
                    target = body.get("username")
                    muted = bool(body.get("muted", True))
                    if not isinstance(target, str) or target not in TEST_USER_MAP or target == ADMIN_USERNAME:
                        self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Invalid user to mute"})
                        return
                    if muted:
                        state.muted_users.add(target)
                    else:
                        state.muted_users.discard(target)
                    state.broadcast({"type": "admin_state", "muted_users": sorted(state.muted_users), "pinned_message": state.pinned_message})
                    self._send_json(HTTPStatus.OK, {"muted_users": sorted(state.muted_users)})
                    return

                if parsed.path == "/api/admin/pin":
                    text = body.get("text")
                    if not isinstance(text, str) or not text.strip():
                        state.pinned_message = None
                    else:
                        state.pinned_message = {"text": text.strip(), "by": user["display_name"]}
                    state.broadcast({"type": "admin_state", "muted_users": sorted(state.muted_users), "pinned_message": state.pinned_message})
                    self._send_json(HTTPStatus.OK, {"pinned_message": state.pinned_message})
                    return

                if parsed.path == "/api/admin/special":
                    text = body.get("body")
                    if not isinstance(text, str) or not text.strip():
                        self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Special message text is required"})
                        return
                    msg = state.add_message(user["username"], GROUP_ROOM_ID, f"⭐ [SPECIAL] {text.strip()}")
                    self._send_json(HTTPStatus.CREATED, {"message": msg})
                    return
                return

            if parsed.path == "/api/messages":
                auth = self._require_auth(query)
                if not auth:
                    return
                user, _ = auth
                body = self._read_json_body()
                if not body:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Invalid JSON body"})
                    return
                recipient = body.get("recipient")
                text = body.get("body")
                is_group = recipient == GROUP_ROOM_ID
                if not isinstance(recipient, str) or (not is_group and recipient not in TEST_USER_MAP):
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Invalid recipient"})
                    return
                if not is_group and recipient == user["username"]:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Cannot message yourself"})
                    return
                if not isinstance(text, str) or not text.strip():
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Message cannot be empty"})
                    return
                if len(text) > 4000:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Message too long"})
                    return
                if user["username"] in state.muted_users:
                    self._send_json(HTTPStatus.FORBIDDEN, {"error": "You are muted by the admin"})
                    return
                msg = state.add_message(user["username"], recipient, text.strip())
                self._send_json(HTTPStatus.CREATED, {"message": msg})
                return

            if parsed.path == "/api/typing":
                auth = self._require_auth(query)
                if not auth:
                    return
                user, _ = auth
                body = self._read_json_body()
                if not body:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Invalid JSON body"})
                    return
                recipient = body.get("recipient")
                is_typing = bool(body.get("typing", False))
                is_group = recipient == GROUP_ROOM_ID
                if not isinstance(recipient, str) or (not is_group and recipient not in TEST_USER_MAP):
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Invalid recipient"})
                    return
                if is_group:
                    targets = set(TEST_USER_MAP.keys()) - {user["username"]}
                else:
                    targets = {recipient}
                state.broadcast(
                    {
                        "type": "typing",
                        "sender": user["username"],
                        "recipient": recipient,
                        "typing": is_typing,
                    },
                    target_users=targets,
                )
                self._send_json(HTTPStatus.OK, {"ok": True})
                return

            if parsed.path.startswith("/api/admin/"):
                auth = self._require_auth(query)
                if not auth:
                    return
                user, _ = auth
                if user["username"] != ADMIN_USERNAME:
                    self._send_json(HTTPStatus.FORBIDDEN, {"error": "Admin access required"})
                    return
                body = self._read_json_body() or {}

                if parsed.path == "/api/admin/delete_all":
                    with state._db_lock:
                        conn = state._connect()
                        conn.execute("DELETE FROM messages")
                        conn.commit()
                        conn.close()
                    state.pinned_message = None
                    state.broadcast({"type": "messages_cleared"})
                    self._send_json(HTTPStatus.OK, {"ok": True})
                    return

                if parsed.path == "/api/admin/mute":
                    target = body.get("username")
                    muted = bool(body.get("muted", True))
                    if not isinstance(target, str) or target not in TEST_USER_MAP or target == ADMIN_USERNAME:
                        self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Invalid user to mute"})
                        return
                    if muted:
                        state.muted_users.add(target)
                    else:
                        state.muted_users.discard(target)
                    state.broadcast({"type": "admin_state", "muted_users": sorted(state.muted_users), "pinned_message": state.pinned_message})
                    self._send_json(HTTPStatus.OK, {"muted_users": sorted(state.muted_users)})
                    return

                if parsed.path == "/api/admin/pin":
                    text = body.get("text")
                    if not isinstance(text, str) or not text.strip():
                        state.pinned_message = None
                    else:
                        state.pinned_message = {"text": text.strip(), "by": user["display_name"]}
                    state.broadcast({"type": "admin_state", "muted_users": sorted(state.muted_users), "pinned_message": state.pinned_message})
                    self._send_json(HTTPStatus.OK, {"pinned_message": state.pinned_message})
                    return

                if parsed.path == "/api/admin/special":
                    text = body.get("body")
                    if not isinstance(text, str) or not text.strip():
                        self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Special message text is required"})
                        return
                    msg = state.add_message(user["username"], GROUP_ROOM_ID, f"⭐ [SPECIAL] {text.strip()}")
                    self._send_json(HTTPStatus.CREATED, {"message": msg})
                    return
                return

            if parsed.path == "/api/signal":
                auth = self._require_auth(query)
                if not auth:
                    return
                user, _ = auth
                body = self._read_json_body()
                if not body:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Invalid JSON body"})
                    return
                recipient = body.get("recipient")
                signal = body.get("signal")
                if not isinstance(recipient, str) or recipient not in TEST_USER_MAP:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Invalid recipient"})
                    return
                if not isinstance(signal, dict):
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Invalid signal payload"})
                    return
                state.broadcast(
                    {
                        "type": "signal",
                        "sender": user["username"],
                        "signal": signal,
                    },
                    target_users={recipient},
                )
                self._send_json(HTTPStatus.OK, {"ok": True})
                return

            if parsed.path.startswith("/api/admin/"):
                auth = self._require_auth(query)
                if not auth:
                    return
                user, _ = auth
                if user["username"] != ADMIN_USERNAME:
                    self._send_json(HTTPStatus.FORBIDDEN, {"error": "Admin access required"})
                    return
                body = self._read_json_body() or {}

                if parsed.path == "/api/admin/delete_all":
                    with state._db_lock:
                        conn = state._connect()
                        conn.execute("DELETE FROM messages")
                        conn.commit()
                        conn.close()
                    state.pinned_message = None
                    state.broadcast({"type": "messages_cleared"})
                    self._send_json(HTTPStatus.OK, {"ok": True})
                    return

                if parsed.path == "/api/admin/mute":
                    target = body.get("username")
                    muted = bool(body.get("muted", True))
                    if not isinstance(target, str) or target not in TEST_USER_MAP or target == ADMIN_USERNAME:
                        self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Invalid user to mute"})
                        return
                    if muted:
                        state.muted_users.add(target)
                    else:
                        state.muted_users.discard(target)
                    state.broadcast({"type": "admin_state", "muted_users": sorted(state.muted_users), "pinned_message": state.pinned_message})
                    self._send_json(HTTPStatus.OK, {"muted_users": sorted(state.muted_users)})
                    return

                if parsed.path == "/api/admin/pin":
                    text = body.get("text")
                    if not isinstance(text, str) or not text.strip():
                        state.pinned_message = None
                    else:
                        state.pinned_message = {"text": text.strip(), "by": user["display_name"]}
                    state.broadcast({"type": "admin_state", "muted_users": sorted(state.muted_users), "pinned_message": state.pinned_message})
                    self._send_json(HTTPStatus.OK, {"pinned_message": state.pinned_message})
                    return

                if parsed.path == "/api/admin/special":
                    text = body.get("body")
                    if not isinstance(text, str) or not text.strip():
                        self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Special message text is required"})
                        return
                    msg = state.add_message(user["username"], GROUP_ROOM_ID, f"⭐ [SPECIAL] {text.strip()}")
                    self._send_json(HTTPStatus.CREATED, {"message": msg})
                    return
                return

            self._send_json(HTTPStatus.NOT_FOUND, {"error": "Not found"})

        def _handle_sse(self, username: str) -> None:
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "text/event-stream; charset=utf-8")
            self.send_header("Cache-Control", "no-cache")
            self.send_header("Connection", "keep-alive")
            self.end_headers()

            sub_id, q = state.subscribe(username)
            try:
                initial = json.dumps(
                    {"type": "presence", "users": state.get_users_with_status()}
                )
                self.wfile.write(f"data: {initial}\n\n".encode("utf-8"))
                self.wfile.flush()

                while True:
                    try:
                        payload = q.get(timeout=15)
                        self.wfile.write(f"data: {payload}\n\n".encode("utf-8"))
                        self.wfile.flush()
                    except queue.Empty:
                        self.wfile.write(b": keepalive\n\n")
                        self.wfile.flush()
            except (BrokenPipeError, ConnectionResetError, OSError):
                pass
            finally:
                state.unsubscribe(sub_id)

    return ChatRequestHandler


def start_mdns_alias(mdns_host: str, port: int, lan_ip: str) -> subprocess.Popen | None:
    """Advertise an mDNS .local alias via macOS dns-sd without changing the Mac's hostname."""
    dns_sd = shutil.which("dns-sd")
    if not dns_sd or not mdns_host or not lan_ip:
        return None
    try:
        proc = subprocess.Popen(
            [dns_sd, "-P", "Wi-Fi Chat", "_http._tcp", "local", str(port), mdns_host, lan_ip],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        time.sleep(0.5)
        if proc.poll() is not None:
            return None
        return proc
    except OSError:
        return None


def create_server(
    host: str = "0.0.0.0",
    port: int = 8000,
    db_path: Path = DEFAULT_DB_PATH,
    mdns_host: str | None = None,
):
    state = ChatState(db_path=db_path)
    server = ThreadingHTTPServer((host, port), make_handler(state, port, mdns_host=mdns_host))
    server.daemon_threads = True
    server.mdns_host = mdns_host
    return server, state


def ensure_self_signed_cert(cert_path: Path, key_path: Path) -> None:
    if cert_path.exists() and key_path.exists():
        return
    subprocess.run(
        [
            "openssl",
            "req",
            "-x509",
            "-newkey",
            "rsa:2048",
            "-keyout",
            str(key_path),
            "-out",
            str(cert_path),
            "-days",
            "365",
            "-nodes",
            "-subj",
            "/CN=a8chating.local",
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


if __name__ == "__main__":
    use_https = "--https" in sys.argv or os.environ.get("USE_HTTPS", "") == "1"
    port = int(os.environ.get("PORT", "8000"))
    host = os.environ.get("HOST", "0.0.0.0")
    requested_mdns = os.environ.get("MDNS_HOST", DEFAULT_MDNS_HOST).strip()

    lan_ips = get_lan_ips()
    mdns_proc = None
    active_mdns_host = None
    if lan_ips and requested_mdns:
        mdns_proc = start_mdns_alias(requested_mdns, port, lan_ips[0])
        if mdns_proc is not None:
            active_mdns_host = requested_mdns

    srv, _ = create_server(host=host, port=port, mdns_host=active_mdns_host)
    scheme = "http"
    if use_https:
        cert_path = Path(__file__).resolve().parent / "cert.pem"
        key_path = Path(__file__).resolve().parent / "key.pem"
        ensure_self_signed_cert(cert_path, key_path)
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.load_cert_chain(certfile=str(cert_path), keyfile=str(key_path))
        srv.socket = ctx.wrap_socket(srv.socket, server_side=True)
        scheme = "https"

    print(f"Chat server running on {scheme}://127.0.0.1:{port}", flush=True)
    if active_mdns_host or lan_ips:
        print("Open on any device on your Wi-Fi (e.g. in Google Chrome):", flush=True)
        if active_mdns_host:
            print(f"  -> {scheme}://{active_mdns_host}:{port}  (Wi-Fi only, Mac name unchanged)", flush=True)
        for ip in lan_ips:
            print(f"  -> {scheme}://{ip}:{port}", flush=True)
    else:
        print("Could not auto-detect Wi-Fi IP; check System Settings > Wi-Fi for your Mac IP.", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down chat server...")
    finally:
        srv.server_close()
        if mdns_proc is not None and mdns_proc.poll() is None:
            mdns_proc.terminate()
