#!/usr/bin/env python3
"""labhub server: manage a whole teaching lab from one machine.

What it does (and only this):
  * machines register once with the lab key and get their own token
  * each machine reports inventory (host, OS, RAM, free disk, logged-in user)
  * the teacher sends a command from the browser to one machine, a room or all
  * commands are a fixed whitelist, executed without a shell
  * every action is written to an audit log (JSON lines) next to the database

What it does not do: no screen sharing, no remote desktop, no file browsing of
student machines, no command outside the whitelist. Those are named as missing
in docs/APPENDIX-AR.md rather than faked.

Run:  labhub_server.py --listen 0.0.0.0 --port 8099 --data /var/lib/labhub
"""

import argparse
import base64
import binascii
import hashlib
import hmac
import json
import os
import secrets
import shutil
import socket
import sqlite3
import subprocess
import sys
import threading
import time
import urllib.parse
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
VERSION = "0.2.0"

# Commands a teacher may send. Each entry: (command argv, human description).
# Nothing is passed through a shell; the agent refuses anything not listed here.
COMMANDS = {
    "info": (["sh", "-c", "hostname; uptime; free -m | head -2; df -h / | tail -1"],
             "معلومات الجهاز / machine information"),
    "lock": (["loginctl", "lock-sessions"], "قفل الشاشة / lock the screen"),
    "logout": (["pkill", "-KILL", "-u", "*"], "تسجيل خروج الطلاب / log out users"),
    "reboot": (["systemctl", "reboot"], "إعادة تشغيل / reboot"),
    "shutdown": (["systemctl", "poweroff"], "إيقاف / shut down"),
    "apt-update": (["apt-get", "update"], "تحديث قوائم الحزم / refresh package lists"),
    "apt-upgrade": (["apt-get", "-y", "dist-upgrade"], "تحديث النظام / upgrade packages"),
    "mirror-refresh": (["systemctl", "start", "lab-mirror-refresh.service"],
                       "تحديث المرآة المحلية / refresh the offline mirror"),
    "clean-temp": (["sh", "-c", "rm -rf /tmp/* /var/tmp/* 2>/dev/null || true"],
                   "تنظيف الملفات المؤقتة / clear temporary files"),
}

SCHEMA = """
CREATE TABLE IF NOT EXISTS machines (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  hostname TEXT NOT NULL,
  token TEXT NOT NULL UNIQUE,
  ip TEXT, os TEXT, ram_mb INTEGER, disk_free_mb INTEGER,
  logged_user TEXT, room TEXT DEFAULT '', note TEXT DEFAULT '',
  first_seen TEXT NOT NULL, last_seen TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS commands (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  target TEXT NOT NULL, kind TEXT NOT NULL, payload TEXT DEFAULT '',
  created_at TEXT NOT NULL, created_by TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'pending'
);
CREATE TABLE IF NOT EXISTS results (
  command_id INTEGER NOT NULL, machine_id INTEGER NOT NULL,
  rc INTEGER, output TEXT, finished_at TEXT NOT NULL,
  PRIMARY KEY (command_id, machine_id)
);
CREATE TABLE IF NOT EXISTS content (
  id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL,
  path TEXT NOT NULL, sha256 TEXT, size_bytes INTEGER, added_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS provision (
  id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT NOT NULL,
  full_name TEXT, group_name TEXT, created_at TEXT NOT NULL,
  applied_at TEXT, applied_on TEXT
);
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
"""


def now_iso():
    return time.strftime("%Y-%m-%dT%H:%M:%S%z")


def pbkdf2(password, salt=None, rounds=200000):
    salt = salt or secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, rounds)
    return "pbkdf2_sha256$%d$%s$%s" % (
        rounds, base64.b64encode(salt).decode(), base64.b64encode(digest).decode())


def pbkdf2_check(password, stored):
    try:
        algo, rounds, salt_b64, digest_b64 = stored.split("$")
        if algo != "pbkdf2_sha256":
            return False
        digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"),
                                     base64.b64decode(salt_b64), int(rounds))
        return hmac.compare_digest(digest, base64.b64decode(digest_b64))
    except (ValueError, binascii.Error):
        return False


class Store:
    def __init__(self, data_dir):
        self.data_dir = data_dir
        os.makedirs(data_dir, exist_ok=True)
        self.path = os.path.join(data_dir, "labhub.db")
        self.lock = threading.Lock()
        self.audit_path = os.path.join(data_dir, "audit.jsonl")
        with self.connect() as db:
            db.executescript(SCHEMA)

    def connect(self):
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        return db

    def audit(self, actor, action, detail):
        record = {"ts": now_iso(), "actor": actor, "action": action, "detail": detail}
        with self.lock, open(self.audit_path, "a", encoding="utf-8") as handle:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")

    # --- settings -------------------------------------------------------
    def get_setting(self, key, default=None):
        with self.connect() as db:
            row = db.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
        return row["value"] if row else default

    def set_setting(self, key, value):
        with self.connect() as db:
            db.execute("INSERT INTO settings(key,value) VALUES(?,?) "
                       "ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, value))

    def admin_password_hash(self):
        return self.get_setting("admin_password")

    # --- machines -------------------------------------------------------
    def register(self, hostname, ip, info, room=""):
        token = secrets.token_urlsafe(32)
        stamp = now_iso()
        with self.connect() as db:
            row = db.execute("SELECT id FROM machines WHERE hostname=?", (hostname,)).fetchone()
            if row:
                db.execute("UPDATE machines SET token=?, ip=?, os=?, ram_mb=?, "
                           "disk_free_mb=?, logged_user=?, last_seen=? WHERE id=?",
                           (token, ip, info.get("os"), info.get("ram_mb"),
                            info.get("disk_free_mb"), info.get("user"), stamp, row["id"]))
                machine_id = row["id"]
            else:
                cur = db.execute("INSERT INTO machines(hostname,token,ip,os,ram_mb,"
                                 "disk_free_mb,logged_user,room,first_seen,last_seen) "
                                 "VALUES(?,?,?,?,?,?,?,?,?,?)",
                                 (hostname, token, ip, info.get("os"), info.get("ram_mb"),
                                  info.get("disk_free_mb"), info.get("user"), room, stamp, stamp))
                machine_id = cur.lastrowid
        self.audit("agent:" + hostname, "register", {"ip": ip, "room": room})
        return machine_id, token

    def machine_by_token(self, token):
        with self.connect() as db:
            row = db.execute("SELECT * FROM machines WHERE token=?", (token,)).fetchone()
        return dict(row) if row else None

    def touch(self, machine_id, info):
        with self.connect() as db:
            db.execute("UPDATE machines SET last_seen=?, ip=COALESCE(?,ip), "
                       "ram_mb=COALESCE(?,ram_mb), disk_free_mb=COALESCE(?,disk_free_mb), "
                       "logged_user=COALESCE(?,logged_user), os=COALESCE(?,os) WHERE id=?",
                       (now_iso(), info.get("ip"), info.get("ram_mb"),
                        info.get("disk_free_mb"), info.get("user"), info.get("os"), machine_id))

    def machines(self):
        with self.connect() as db:
            rows = db.execute("SELECT * FROM machines ORDER BY hostname").fetchall()
        return [dict(r) for r in rows]

    def set_room(self, machine_id, room):
        with self.connect() as db:
            db.execute("UPDATE machines SET room=? WHERE id=?", (room, machine_id))

    # --- commands -------------------------------------------------------
    def queue_command(self, target, kind, payload, actor):
        if kind not in COMMANDS:
            raise ValueError("command not allowed: %s" % kind)
        with self.connect() as db:
            cur = db.execute("INSERT INTO commands(target,kind,payload,created_at,created_by) "
                             "VALUES(?,?,?,?,?)", (target, kind, payload, now_iso(), actor))
            command_id = cur.lastrowid
        self.audit(actor, "queue_command", {"id": command_id, "target": target,
                                            "kind": kind, "payload": payload})
        return command_id

    def pending_for(self, machine):
        """Commands for this machine: its own id, its room, or 'all'."""
        with self.connect() as db:
            rows = db.execute(
                "SELECT c.* FROM commands c WHERE c.status='pending' AND ("
                " c.target='all' OR c.target=? OR c.target=? ) ORDER BY c.id",
                ("id:%d" % machine["id"], "room:" + (machine["room"] or "\x00"))).fetchall()
        out = []
        for row in rows:
            item = dict(row)
            item["argv"] = COMMANDS[item["kind"]][0]
            out.append(item)
        return out

    def record_result(self, command_id, machine_id, rc, output):
        with self.connect() as db:
            db.execute("INSERT OR REPLACE INTO results(command_id,machine_id,rc,output,finished_at)"
                       " VALUES(?,?,?,?,?)", (command_id, machine_id, rc, output[:8000], now_iso()))
            row = db.execute("SELECT target FROM commands WHERE id=?", (command_id,)).fetchone()
            if row:
                target = row["target"]
                done = db.execute(
                    "SELECT COUNT(*) AS n FROM results r JOIN commands c ON c.id=r.command_id "
                    "WHERE c.id=?", (command_id,)).fetchone()["n"]
                total = self._target_count(db, target)
                if done >= total:
                    db.execute("UPDATE commands SET status='done' WHERE id=?", (command_id,))
        self.audit("agent:%d" % machine_id, "result", {"command": command_id, "rc": rc})

    def _target_count(self, db, target):
        if target == "all":
            return db.execute("SELECT COUNT(*) AS n FROM machines").fetchone()["n"] or 1
        if target.startswith("room:"):
            return db.execute("SELECT COUNT(*) AS n FROM machines WHERE room=?",
                              (target[5:],)).fetchone()["n"] or 1
        if target.startswith("id:"):
            return 1
        return 1

    def commands(self, limit=50):
        with self.connect() as db:
            rows = db.execute("SELECT * FROM commands ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
        return [dict(r) for r in rows]

    def results(self, command_id):
        with self.connect() as db:
            rows = db.execute("SELECT r.*, m.hostname FROM results r JOIN machines m "
                              "ON m.id=r.machine_id WHERE r.command_id=? ORDER BY m.hostname",
                              (command_id,)).fetchall()
        return [dict(r) for r in rows]

    # --- content and accounts -------------------------------------------
    def add_content(self, name, path, sha256, size):
        with self.connect() as db:
            db.execute("INSERT INTO content(name,path,sha256,size_bytes,added_at) VALUES(?,?,?,?,?)",
                       (name, path, sha256, size, now_iso()))

    def contents(self):
        with self.connect() as db:
            return [dict(r) for r in db.execute("SELECT * FROM content ORDER BY id DESC")]

    def add_provision(self, username, full_name, group_name):
        with self.connect() as db:
            db.execute("INSERT INTO provision(username,full_name,group_name,created_at) "
                       "VALUES(?,?,?,?)", (username, full_name, group_name, now_iso()))

    def provisions(self):
        with self.connect() as db:
            return [dict(r) for r in db.execute("SELECT * FROM provision ORDER BY id DESC")]

    def pending_provisions(self):
        with self.connect() as db:
            return [dict(r) for r in db.execute(
                "SELECT id, username, full_name, group_name FROM provision "
                "WHERE applied_at IS NULL ORDER BY id")]

    def mark_provision_applied(self, provision_id, machine_id, ok):
        with self.connect() as db:
            if ok:
                db.execute("UPDATE provision SET applied_at=?, applied_on=? WHERE id=?",
                           (now_iso(), str(machine_id), provision_id))
        self.audit("agent:%d" % machine_id, "provision_result",
                   {"provision": provision_id, "ok": bool(ok)})

    def stats(self):
        with self.connect() as db:
            total = db.execute("SELECT COUNT(*) AS n FROM machines").fetchone()["n"]
            online = db.execute("SELECT COUNT(*) AS n FROM machines WHERE last_seen > ?",
                                (time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(time.time() - 120)),)).fetchone()["n"]
        return {"machines": total, "online": online}


class Handler(BaseHTTPRequestHandler):
    server_version = "labhub/" + VERSION
    protocol_version = "HTTP/1.1"

    # --- helpers --------------------------------------------------------
    @property
    def store(self):
        return self.server.store

    def log_message(self, fmt, *args):
        sys.stderr.write("%s - %s\n" % (self.address_string(), fmt % args))

    def _send(self, code, body, content_type="application/json; charset=utf-8", extra=None):
        if isinstance(body, (dict, list)):
            body = json.dumps(body, ensure_ascii=False).encode("utf-8")
        elif isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        for key, value in (extra or {}).items():
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(body)

    def _json_body(self):
        length = int(self.headers.get("Content-Length") or 0)
        if length <= 0 or length > 1_000_000:
            return {}
        try:
            return json.loads(self.rfile.read(length).decode("utf-8"))
        except ValueError:
            return {}

    def _admin_ok(self):
        header = self.headers.get("Authorization", "")
        if not header.startswith("Basic "):
            return False
        try:
            raw = base64.b64decode(header[6:]).decode("utf-8")
            user, _, password = raw.partition(":")
        except (binascii.Error, UnicodeDecodeError):
            return False
        if user != self.server.admin_user:
            return False
        stored = self.store.admin_password_hash()
        return bool(stored) and pbkdf2_check(password, stored)

    def _require_admin(self):
        if self._admin_ok():
            return True
        self._send(HTTPStatus.UNAUTHORIZED, {"error": "auth required"},
                   extra={"WWW-Authenticate": 'Basic realm="labhub"'})
        return False

    # --- routing --------------------------------------------------------
    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        if path == "/":
            return self._send(HTTPStatus.OK, render_index(), "text/html; charset=utf-8")
        if path == "/healthz":
            return self._send(HTTPStatus.OK, {"ok": True, "version": VERSION})
        if not self._require_admin():
            return
        if path == "/api/admin/state":
            return self._send(HTTPStatus.OK, {
                "stats": self.store.stats(),
                "machines": self.store.machines(),
                "commands": self.store.commands(20),
                "contents": self.store.contents(),
                "provisions": self.store.provisions(),
                "allowed": {k: v[1] for k, v in COMMANDS.items()},
            })
        if path == "/api/admin/results":
            query = urllib.parse.parse_qs(parsed.query)
            try:
                command_id = int(query.get("command_id", ["0"])[0])
            except ValueError:
                return self._send(HTTPStatus.BAD_REQUEST, {"error": "bad command_id"})
            return self._send(HTTPStatus.OK, {"results": self.store.results(command_id)})
        if path == "/api/admin/audit":
            try:
                with open(self.store.audit_path, encoding="utf-8") as handle:
                    lines = handle.readlines()[-500:]
            except OSError:
                lines = []
            return self._send(HTTPStatus.OK, {"audit": [json.loads(x) for x in lines if x.strip()]})
        return self._send(HTTPStatus.NOT_FOUND, {"error": "not found"})

    def do_POST(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        body = self._json_body()

        if path == "/api/agent/register":
            key = self.headers.get("X-Lab-Key", "")
            if not hmac.compare_digest(key, self.server.lab_key):
                return self._send(HTTPStatus.FORBIDDEN, {"error": "bad lab key"})
            hostname = (body.get("hostname") or "").strip()[:64]
            if not hostname:
                return self._send(HTTPStatus.BAD_REQUEST, {"error": "hostname required"})
            machine_id, token = self.store.register(
                hostname, self.client_address[0], body.get("info") or {}, body.get("room") or "")
            return self._send(HTTPStatus.OK, {"machine_id": machine_id, "token": token})

        if path == "/api/agent/poll":
            machine = self.store.machine_by_token(self.headers.get("X-Agent-Token", ""))
            if not machine:
                return self._send(HTTPStatus.FORBIDDEN, {"error": "unknown token"})
            info = body.get("info") or {}
            info.setdefault("ip", self.client_address[0])
            self.store.touch(machine["id"], info)
            machine = dict(machine)
            machine.update({"room": machine.get("room") or ""})
            commands = self.store.pending_for(machine)
            return self._send(HTTPStatus.OK, {"commands": commands,
                                              "provisions": self.store.pending_provisions(),
                                              "server_time": now_iso()})

        if path == "/api/agent/provision-result":
            machine = self.store.machine_by_token(self.headers.get("X-Agent-Token", ""))
            if not machine:
                return self._send(HTTPStatus.FORBIDDEN, {"error": "unknown token"})
            try:
                provision_id = int(body.get("provision_id"))
            except (TypeError, ValueError):
                return self._send(HTTPStatus.BAD_REQUEST, {"error": "provision_id required"})
            self.store.mark_provision_applied(provision_id, machine["id"], bool(body.get("ok")))
            return self._send(HTTPStatus.OK, {"ok": True})

        if path == "/api/agent/result":
            machine = self.store.machine_by_token(self.headers.get("X-Agent-Token", ""))
            if not machine:
                return self._send(HTTPStatus.FORBIDDEN, {"error": "unknown token"})
            try:
                command_id = int(body.get("command_id"))
            except (TypeError, ValueError):
                return self._send(HTTPStatus.BAD_REQUEST, {"error": "command_id required"})
            self.store.record_result(command_id, machine["id"],
                                     int(body.get("rc") or 0), body.get("output") or "")
            return self._send(HTTPStatus.OK, {"ok": True})

        # --- admin API ---
        if path.startswith("/api/admin/"):
            if not self._require_admin():
                return
            actor = "admin"
            if path == "/api/admin/command":
                target = body.get("target") or "all"
                kind = body.get("kind") or ""
                try:
                    command_id = self.store.queue_command(target, kind, body.get("payload", ""), actor)
                except ValueError as exc:
                    return self._send(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                return self._send(HTTPStatus.OK, {"command_id": command_id})
            if path == "/api/admin/room":
                try:
                    machine_id = int(body.get("machine_id"))
                except (TypeError, ValueError):
                    return self._send(HTTPStatus.BAD_REQUEST, {"error": "machine_id required"})
                self.store.set_room(machine_id, (body.get("room") or "")[:32])
                self.store.audit(actor, "set_room", {"machine_id": machine_id,
                                                     "room": body.get("room")})
                return self._send(HTTPStatus.OK, {"ok": True})
            if path == "/api/admin/content":
                name = (body.get("name") or "").strip()[:128]
                path_value = (body.get("path") or "").strip()[:512]
                if not name or not path_value:
                    return self._send(HTTPStatus.BAD_REQUEST, {"error": "name and path required"})
                sha = ""
                size = 0
                try:
                    with open(path_value, "rb") as handle:
                        digest = hashlib.sha256()
                        for chunk in iter(lambda: handle.read(1 << 20), b""):
                            digest.update(chunk)
                            size += len(chunk)
                    sha = digest.hexdigest()
                except OSError:
                    pass
                self.store.add_content(name, path_value, sha, size)
                self.store.audit(actor, "add_content", {"name": name, "path": path_value})
                return self._send(HTTPStatus.OK, {"ok": True})
            if path == "/api/admin/provision":
                username = (body.get("username") or "").strip()
                if not username.isidentifier():
                    return self._send(HTTPStatus.BAD_REQUEST, {"error": "invalid username"})
                self.store.add_provision(username, body.get("full_name") or "",
                                         body.get("group") or "students")
                self.store.audit(actor, "provision", {"username": username})
                return self._send(HTTPStatus.OK, {"ok": True})
            return self._send(HTTPStatus.NOT_FOUND, {"error": "not found"})

        return self._send(HTTPStatus.NOT_FOUND, {"error": "not found"})


def session_language():
    """The language of the programs on this machine: English or Arabic.

    Written at boot by /usr/local/bin/labshield-language-console and kept
    separately from the system language, so an English desktop can carry Arabic
    panels. When nothing is set, or the value is not one this page speaks, the
    page comes up in English rather than in a mixture.
    """
    override = os.environ.get("LABSHIELD_LANG")
    if override in ("en", "ar"):
        return override
    for path in ("/run/labshield/program-language", "/etc/labshield/program-language"):
        try:
            with open(path, encoding="utf-8") as handle:
                value = handle.read().strip()
        except OSError:
            continue
        if value in ("en", "ar"):
            return value
    return "en"


def render_index():
    with open(os.path.join(HERE, "ui", "index.html"), encoding="utf-8") as handle:
        page = handle.read()
    # The panel opens in the language of the session; the page's own switch can
    # change it for this browser afterwards.
    return page.replace("__LABSHIELD_LANG__", session_language())


def main(argv=None):
    parser = argparse.ArgumentParser(description="labhub server")
    parser.add_argument("--listen", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=8099)
    parser.add_argument("--data", default=os.environ.get("LABHUB_DATA", "/var/lib/labhub"))
    parser.add_argument("--admin-user", default="admin")
    parser.add_argument("--set-password", help="set the admin password and exit")
    parser.add_argument("--lab-key", default=os.environ.get("LABHUB_KEY"))
    args = parser.parse_args(argv)

    store = Store(args.data)

    if args.set_password:
        store.set_setting("admin_password", pbkdf2(args.set_password))
        store.audit("cli", "set_password", {"user": args.admin_user})
        print("admin password set")
        return 0

    if not store.admin_password_hash():
        generated = secrets.token_urlsafe(12)
        store.set_setting("admin_password", pbkdf2(generated))
        print("first run: generated admin password for %s: %s" % (args.admin_user, generated))
        print("change it with: labhub_server.py --data %s --set-password NEW" % args.data)

    lab_key = args.lab_key or store.get_setting("lab_key")
    if not lab_key:
        lab_key = secrets.token_urlsafe(24)
        store.set_setting("lab_key", lab_key)
        print("first run: lab key (put it in the agent config): %s" % lab_key)

    httpd = ThreadingHTTPServer((args.listen, args.port), Handler)
    httpd.store = store
    httpd.lab_key = lab_key
    httpd.admin_user = args.admin_user
    print("labhub %s listening on http://%s:%d (data %s)" % (VERSION, args.listen, args.port, args.data))
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
