#!/usr/bin/env python3
"""«درع» admin panel: one Arabic page that shows and exports device state.

It answers three questions an administrator actually asks:
  1. Are the device controls on this machine in place? (checks.py, live state)
  2. What happened here recently? (audit log tail)
  3. Give me the audit records to hand over. (audit_export bundle)

Wording rule, deliberate: this page never says the machine "is compliant".
Device controls support an organisation's PDPL duties; they are not a
certificate and not legal advice.

Run: shield_admin.py --port 8100 --data /var/lib/shield --root /
"""

import argparse
import base64
import binascii
import hashlib
import hmac
import json
import os
import secrets
import subprocess
import sys
import time
import urllib.parse
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import checks  # noqa: E402

VERSION = "0.3.1"
# An admin session lasts a working day; the password is not kept anywhere.
SESSION_SECONDS = 8 * 60 * 60
AUDIT_LOG = "/var/log/audit/audit.log"


def pbkdf2(password, salt=None, rounds=200000):
    salt = salt or secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, rounds)
    return "pbkdf2_sha256$%d$%s$%s" % (rounds, base64.b64encode(salt).decode(),
                                       base64.b64encode(digest).decode())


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


class Settings:
    def __init__(self, data_dir):
        self.dir = data_dir
        os.makedirs(data_dir, exist_ok=True)
        self.path = os.path.join(data_dir, "settings.json")
        self.audit_path = os.path.join(data_dir, "panel-audit.jsonl")
        self.data = {}
        try:
            with open(self.path, encoding="utf-8") as handle:
                self.data = json.load(handle)
        except (OSError, ValueError):
            self.data = {}

    def save(self):
        with open(self.path, "w", encoding="utf-8") as handle:
            json.dump(self.data, handle, ensure_ascii=False, indent=1)

    def get(self, key, default=None):
        return self.data.get(key, default)

    def set(self, key, value):
        self.data[key] = value
        self.save()

    def audit(self, action, detail):
        record = {"ts": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "action": action, "detail": detail}
        with open(self.audit_path, "a", encoding="utf-8") as handle:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")

    def exports(self):
        out_dir = self.get("export_dir", os.path.join(self.dir, "exports"))
        items = []
        try:
            for name in sorted(os.listdir(out_dir), reverse=True):
                if not name.endswith(".zip"):
                    continue
                path = os.path.join(out_dir, name)
                items.append({"name": name, "size": os.path.getsize(path),
                              "mtime": time.strftime("%Y-%m-%d %H:%M",
                                                     time.localtime(os.path.getmtime(path)))})
        except OSError:
            pass
        return items[:20]


class Handler(BaseHTTPRequestHandler):
    server_version = "shield-admin/" + VERSION
    protocol_version = "HTTP/1.1"

    @property
    def settings(self):
        return self.server.settings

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
        self.send_header("X-Frame-Options", "DENY")
        token = getattr(self, "_new_session", None)
        if token:
            self.send_header("Set-Cookie",
                             "shield_session=%s; HttpOnly; SameSite=Strict; Path=/"
                             % token)
            self._new_session = None
        for key, value in (extra or {}).items():
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(body)

    def _body(self):
        length = int(self.headers.get("Content-Length") or 0)
        if not length or length > 1_000_000:
            return {}
        try:
            return json.loads(self.rfile.read(length).decode("utf-8"))
        except ValueError:
            return {}

    def _session_ok(self):
        cookie = self.headers.get("Cookie", "")
        for part in cookie.split(";"):
            name, _, value = part.strip().partition("=")
            if name == "shield_session":
                return self.server.sessions.get(value, 0) > time.time()
        return False

    def _admin_ok(self):
        header = self.headers.get("Authorization", "")
        if not header.startswith("Basic "):
            return False
        try:
            user, _, password = base64.b64decode(header[6:]).decode("utf-8").partition(":")
        except (binascii.Error, UnicodeDecodeError):
            return False
        stored = self.settings.get("admin_password")
        return user == self.server.admin_user and bool(stored) and pbkdf2_check(password, stored)

    def _require(self):
        if self._session_ok():
            return True
        if self._admin_ok():
            # A correct password buys a session, so a refresh of the page does
            # not ask for it again. Without this the panel asks for the password
            # on every reload, which on a real machine means retyping it all day.
            token = secrets.token_urlsafe(24)
            self.server.sessions[token] = time.time() + SESSION_SECONDS
            self._new_session = token
            return True
        # No WWW-Authenticate: that header makes the browser open its own
        # credential dialog, which cannot be styled, cannot be labelled in
        # Arabic, and pops up again on every refresh. The page carries a form.
        self._send(HTTPStatus.UNAUTHORIZED, {"error": "auth required", "login": True})
        return False

    def _login(self):
        body = self._body()
        user = str(body.get("user") or "")
        password = str(body.get("password") or "")
        stored = self.settings.get("admin_password")
        if not (user == self.server.admin_user and stored and pbkdf2_check(password, stored)):
            self.settings.audit("login_failed", {"user": user[:40]})
            return self._send(HTTPStatus.FORBIDDEN, {"ok": False,
                                                     "error": "اسم المستخدم أو كلمة السر غير صحيحة"})
        token = secrets.token_urlsafe(24)
        self.server.sessions[token] = time.time() + SESSION_SECONDS
        self._new_session = token
        self.settings.audit("login", {"user": user[:40]})
        return self._send(HTTPStatus.OK, {"ok": True})

    # --- routes ---------------------------------------------------------
    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        if path == "/":
            with open(os.path.join(HERE, "ui", "index.html"), encoding="utf-8") as handle:
                page = handle.read()
            # The panel opens in the language of the session; the page's own
            # switch can change it for this browser afterwards.
            page = page.replace("__LABSHIELD_LANG__", session_language())
            return self._send(HTTPStatus.OK, page, "text/html; charset=utf-8")
        if path == "/healthz":
            return self._send(HTTPStatus.OK, {"ok": True, "version": VERSION})
        if not self._require():
            return
        if path == "/api/state":
            root = self.server.root
            results = checks.run_all(root)
            return self._send(HTTPStatus.OK, {
                "checks": results,
                "summary": checks.summary(results),
                "system": system_info(root),
                "settings": {k: v for k, v in self.settings.data.items() if k != "admin_password"},
                "exports": self.settings.exports(),
                "version": VERSION,
            })
        if path == "/api/audit":
            query = urllib.parse.parse_qs(parsed.query)
            limit = min(int(query.get("limit", ["80"])[0] or 80), 500)
            return self._send(HTTPStatus.OK, {"lines": tail_audit(self.server.root, limit)})
        if path.startswith("/api/download/"):
            name = os.path.basename(urllib.parse.unquote(path[len("/api/download/"):]))
            out_dir = self.settings.get("export_dir", os.path.join(self.settings.dir, "exports"))
            target = os.path.join(out_dir, name)
            if not os.path.exists(target):
                return self._send(HTTPStatus.NOT_FOUND, {"error": "no such export"})
            with open(target, "rb") as handle:
                payload = handle.read()
            return self._send(HTTPStatus.OK, payload, "application/zip",
                              {"Content-Disposition": 'attachment; filename="%s"' % name})
        return self._send(HTTPStatus.NOT_FOUND, {"error": "not found"})

    def do_POST(self):
        path = urllib.parse.urlparse(self.path).path
        if path == "/api/login":
            return self._login()
        if not self._require():
            return
        body = self._body()
        if path == "/api/export":
            out_dir = self.settings.get("export_dir", os.path.join(self.settings.dir, "exports"))
            command = [sys.executable, os.path.join(HERE, "..", "audit_export", "audit_export.py"),
                       "export", "--out", out_dir]
            log_path = self.settings.get("audit_log", os.path.join(self.server.root, AUDIT_LOG.lstrip("/")))
            if os.path.exists(log_path):
                command += ["--input", log_path]
            try:
                completed = subprocess.run(command, capture_output=True, text=True, timeout=120)
            except (OSError, subprocess.SubprocessError) as exc:
                return self._send(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": str(exc)})
            if completed.returncode != 0:
                return self._send(HTTPStatus.INTERNAL_SERVER_ERROR,
                                  {"error": completed.stderr[-500:] or "export failed"})
            result = json.loads(completed.stdout.strip().splitlines()[-1])
            self.settings.audit("export", {"bundle": os.path.basename(result["bundle"])})
            result["name"] = os.path.basename(result["bundle"])
            return self._send(HTTPStatus.OK, result)
        if path == "/api/verify":
            name = os.path.basename(body.get("name") or "")
            out_dir = self.settings.get("export_dir", os.path.join(self.settings.dir, "exports"))
            target = os.path.join(out_dir, name)
            if not os.path.exists(target):
                return self._send(HTTPStatus.NOT_FOUND, {"error": "no such export"})
            completed = subprocess.run(
                [sys.executable, os.path.join(HERE, "..", "audit_export", "audit_export.py"),
                 "verify", target], capture_output=True, text=True, timeout=60)
            try:
                result = json.loads(completed.stdout.strip().splitlines()[-1])
            except (ValueError, IndexError):
                result = {"ok": False, "error": completed.stderr[-300:]}
            self.settings.audit("verify", {"bundle": name, "ok": result.get("ok")})
            return self._send(HTTPStatus.OK, result)
        if path == "/api/settings":
            for key in ("organisation", "admin_note", "export_dir", "audit_log"):
                if key in body:
                    self.settings.set(key, str(body[key])[:400])
            self.settings.audit("settings", {k: body[k] for k in body if k in
                                             ("organisation", "admin_note", "export_dir", "audit_log")})
            return self._send(HTTPStatus.OK, {"ok": True})
        return self._send(HTTPStatus.NOT_FOUND, {"error": "not found"})


def tail_audit(root, limit):
    path = os.path.join(root, AUDIT_LOG.lstrip("/"))
    try:
        with open(path, encoding="utf-8", errors="replace") as handle:
            lines = handle.readlines()[-limit:]
    except OSError:
        return []
    return [line.rstrip("\n") for line in lines]


def system_info(root="/"):
    info = {"hostname": os.uname().nodename, "kernel": os.uname().release,
            "checked_root": root}
    try:
        with open(os.path.join(root, "etc/os-release"), encoding="utf-8") as handle:
            for line in handle:
                if line.startswith("PRETTY_NAME="):
                    info["os"] = line.split("=", 1)[1].strip().strip('"')
    except OSError:
        info["os"] = "unknown"
    return info


def main(argv=None):
    parser = argparse.ArgumentParser(description="shield admin panel")
    parser.add_argument("--listen", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8100)
    parser.add_argument("--data", default=os.environ.get("SHIELD_DATA", "/var/lib/shield"))
    parser.add_argument("--root", default="/", help="root prefix the checks read")
    parser.add_argument("--admin-user", default="admin")
    parser.add_argument("--set-password")
    args = parser.parse_args(argv)

    settings = Settings(args.data)
    if args.set_password:
        settings.set("admin_password", pbkdf2(args.set_password))
        settings.audit("set_password", {})
        print("admin password set")
        return 0
    if not settings.get("admin_password"):
        generated = secrets.token_urlsafe(12)
        settings.set("admin_password", pbkdf2(generated))
        print("first run: generated admin password for %s: %s" % (args.admin_user, generated))

    httpd = ThreadingHTTPServer((args.listen, args.port), Handler)
    httpd.settings = settings
    httpd.admin_user = args.admin_user
    httpd.sessions = {}
    httpd.root = args.root
    print("shield-admin %s on http://%s:%d (checks read %s)" % (VERSION, args.listen, args.port, args.root))
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())

