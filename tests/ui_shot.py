#!/usr/bin/env python3
"""Screenshot a local web UI with headless Chrome, through a tiny auth proxy.

Used to verify visually what the labhub and shield-admin pages actually render
(Arabic, right-to-left) instead of trusting the HTML source.

    python3 tests/ui_shot.py --app labhub --data /tmp/labhub-e2e-xxx/data \
        --password pw --out /downloads/labhub.png
"""

import argparse
import base64
import json
import os
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)


class Proxy(BaseHTTPRequestHandler):
    target = "http://127.0.0.1:8200"
    auth = ""

    def log_message(self, *args):
        pass

    def _forward(self, method):
        length = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(length) if length else None
        request = urllib.request.Request(self.target + self.path, data=body, method=method,
                                        headers={"Authorization": self.auth,
                                                 "Content-Type": self.headers.get(
                                                     "Content-Type", "application/json")})
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                payload = response.read()
                self.send_response(response.status)
                self.send_header("Content-Type", response.headers.get("Content-Type",
                                                                     "text/html; charset=utf-8"))
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)
        except urllib.error.HTTPError as exc:
            payload = exc.read()
            self.send_response(exc.code)
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

    def do_GET(self):
        self._forward("GET")

    def do_POST(self):
        self._forward("POST")


def start_proxy(port, target, auth):
    handler = type("BoundProxy", (Proxy,), {"target": target, "auth": auth})
    server = ThreadingHTTPServer(("127.0.0.1", port), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--app", required=True, choices=["labhub", "shield"])
    ap.add_argument("--data", required=True)
    ap.add_argument("--password", default="e2e-test-password")
    ap.add_argument("--user", default="admin")
    ap.add_argument("--out", required=True)
    ap.add_argument("--size", default="1280,1600")
    ap.add_argument("--wait", type=int, default=6000)
    ap.add_argument("--root", default="/", help="root prefix for shield checks")
    args = ap.parse_args()

    if args.app == "labhub":
        server_script = os.path.join(ROOT, "apps", "labhub", "labhub_server.py")
        command = [sys.executable, server_script, "--data", args.data, "--port", "8200",
                   "--listen", "127.0.0.1"]
    else:
        server_script = os.path.join(ROOT, "apps", "shield_admin", "shield_admin.py")
        command = [sys.executable, server_script, "--data", args.data, "--port", "8200",
                   "--listen", "127.0.0.1", "--set-password", args.password]

    env = dict(os.environ)
    if args.app == "shield":
        subprocess.run(command, check=True, capture_output=True, env=env)
        command = [sys.executable, server_script, "--data", args.data, "--port", "8200",
                   "--listen", "127.0.0.1", "--root", args.root]
    server = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                              text=True, env=env)
    auth = base64.b64encode(("%s:%s" % (args.user, args.password)).encode()).decode()
    proxy = start_proxy(8201, "http://127.0.0.1:8200", "Basic " + auth)
    try:
        time.sleep(1.5)
        chrome = ["google-chrome", "--headless=new", "--no-sandbox", "--disable-gpu",
                  "--hide-scrollbars", "--force-device-scale-factor=1",
                  "--window-size=" + args.size, "--virtual-time-budget=%d" % args.wait,
                  "--screenshot=" + args.out, "http://127.0.0.1:8201/"]
        result = subprocess.run(chrome, capture_output=True, text=True, timeout=90)
        if not os.path.exists(args.out):
            print(result.stdout[-2000:], result.stderr[-2000:])
            return 1
        print("saved", args.out, os.path.getsize(args.out), "bytes")
        return 0
    finally:
        proxy.shutdown()
        server.terminate()
        try:
            server.wait(timeout=5)
        except subprocess.TimeoutExpired:
            server.kill()


if __name__ == "__main__":
    sys.exit(main())
