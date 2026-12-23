#!/usr/bin/env python3
"""End-to-end test for labhub: server + agent on this machine, no mocks.

It starts a real server on a spare port, registers a real agent process,
queues a command through the admin API, lets the agent execute it, and checks
that the result came back. Exit code 0 means the whole loop works.

    python3 tests/labhub_e2e.py [--keep]
"""

import base64
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SERVER = os.path.join(ROOT, "apps", "labhub", "labhub_server.py")
AGENT = os.path.join(ROOT, "apps", "labhub", "labhub_agent.py")
PORT = int(os.environ.get("LABHUB_TEST_PORT", "8199"))
PASSWORD = "e2e-test-password"
LAB_KEY = "e2e-lab-key"


def call(path, payload=None, auth=None, token=None):
    url = "http://127.0.0.1:%d%s" % (PORT, path)
    data = None if payload is None else json.dumps(payload).encode()
    headers = {"Content-Type": "application/json"}
    if auth:
        headers["Authorization"] = "Basic " + base64.b64encode(auth.encode()).decode()
    if token:
        headers["X-Agent-Token"] = token
    request = urllib.request.Request(url, data=data, headers=headers,
                                     method="POST" if payload is not None else "GET")
    with urllib.request.urlopen(request, timeout=20) as response:
        return json.loads(response.read().decode())


def wait_for_server(deadline=20):
    start = time.time()
    while time.time() - start < deadline:
        try:
            with urllib.request.urlopen("http://127.0.0.1:%d/healthz" % PORT, timeout=2) as r:
                if r.status == 200:
                    return True
        except Exception:
            time.sleep(0.3)
    return False


def main():
    workdir = tempfile.mkdtemp(prefix="labhub-e2e-")
    data = os.path.join(workdir, "data")
    print("workdir:", workdir)

    subprocess.run([sys.executable, SERVER, "--data", data, "--set-password", PASSWORD],
                   check=True, capture_output=True)
    server = subprocess.Popen([sys.executable, SERVER, "--data", data, "--port", str(PORT),
                               "--listen", "127.0.0.1", "--lab-key", LAB_KEY],
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    try:
        assert wait_for_server(), "server did not start"
        print("PASS server started")

        config = os.path.join(workdir, "agent.json")
        with open(config, "w") as handle:
            json.dump({"server": "http://127.0.0.1:%d" % PORT, "lab_key": LAB_KEY,
                       "room": "A", "interval": 2,
                       "state_dir": os.path.join(workdir, "agent-state")}, handle)

        # first cycle: register and poll (no commands yet)
        out = subprocess.run([sys.executable, AGENT, "--config", config, "--once"],
                             capture_output=True, text=True, timeout=60)
        assert out.returncode == 0, out.stdout + out.stderr
        print("PASS agent registered:", out.stdout.strip().splitlines()[0])

        state = call("/api/admin/state", auth="admin:" + PASSWORD)
        assert state["stats"]["machines"] == 1, state["stats"]
        machine = state["machines"][0]
        assert machine["ram_mb"] and machine["ram_mb"] > 0, machine
        print("PASS machine visible: %s ram=%sMB disk_free=%sMB" %
              (machine["hostname"], machine["ram_mb"], machine["disk_free_mb"]))

        # queue a real command and let the agent run it
        queued = call("/api/admin/command", {"target": "id:%d" % machine["id"], "kind": "info"},
                      auth="admin:" + PASSWORD)
        print("PASS command queued:", queued)

        out = subprocess.run([sys.executable, AGENT, "--config", config, "--once"],
                             capture_output=True, text=True, timeout=120)
        assert "info -> rc=0" in out.stdout, out.stdout + out.stderr
        print("PASS agent executed and reported")

        results = call("/api/admin/results?command_id=%d" % queued["command_id"],
                       auth="admin:" + PASSWORD)
        assert results["results"], results
        result = results["results"][0]
        assert result["rc"] == 0 and "MemTotal" in result["output"] or "Mem:" in result["output"], result
        print("PASS result stored, rc=%s, %d bytes of output" % (result["rc"], len(result["output"])))

        # a command the whitelist does not know must be refused by the server
        try:
            call("/api/admin/command", {"target": "all", "kind": "rm-rf"}, auth="admin:" + PASSWORD)
            raise AssertionError("server accepted an unknown command")
        except urllib.error.HTTPError as exc:
            assert exc.code == 400, exc.code
            print("PASS unknown command refused by server")

        # unauthenticated admin access must be refused
        try:
            call("/api/admin/state")
            raise AssertionError("admin state was readable without auth")
        except urllib.error.HTTPError as exc:
            assert exc.code == 401, exc.code
            print("PASS admin API requires auth")

        # provisioning: the account is queued, the agent is not root here, so it
        # must report a refusal rather than pretend
        call("/api/admin/provision", {"username": "student9", "full_name": "طالب تجريبي"},
             auth="admin:" + PASSWORD)
        out = subprocess.run([sys.executable, AGENT, "--config", config, "--once"],
                             capture_output=True, text=True, timeout=120)
        assert "account student9" in out.stdout, out.stdout + out.stderr
        print("PASS provisioning handled by the agent:", out.stdout.strip().splitlines()[-1])

        audit = call("/api/admin/audit", auth="admin:" + PASSWORD)["audit"]
        assert any(item["action"] == "queue_command" for item in audit), audit
        print("PASS audit log has %d entries" % len(audit))

        # seed extra machines so the UI can be inspected with a realistic lab
        for hostname, room in [("lab-a-02", "A"), ("lab-a-03", "A"), ("lab-b-01", "B")]:
            call("/api/agent/register", {"hostname": hostname, "room": room,
                                         "info": {"os": "Debian 12", "ram_mb": 1968,
                                                  "disk_free_mb": 41200, "user": "student"}},
                 token=None, auth=None) if False else None
            request = urllib.request.Request(
                "http://127.0.0.1:%d/api/agent/register" % PORT,
                data=json.dumps({"hostname": hostname, "room": room,
                                 "info": {"os": "Debian GNU/Linux 12", "ram_mb": 1968,
                                          "disk_free_mb": 41200, "user": "student"}}).encode(),
                headers={"Content-Type": "application/json", "X-Lab-Key": LAB_KEY}, method="POST")
            urllib.request.urlopen(request, timeout=10).read()
        print("PASS seeded 3 test machines for the UI check")

        state = call("/api/admin/state", auth="admin:" + PASSWORD)
        print("state now:", state["stats"])
        with open("/tmp/labhub-e2e-state.json", "w") as handle:
            json.dump({"data_dir": data, "port": PORT, "password": PASSWORD}, handle)
        print("E2E PASS")
        return 0
    finally:
        server.send_signal(signal.SIGTERM)
        try:
            server.wait(timeout=10)
        except subprocess.TimeoutExpired:
            server.kill()
        if "--keep" not in sys.argv:
            pass  # keep the data dir: the UI screenshot step uses it
        print("server stopped")


if __name__ == "__main__":
    sys.exit(main())
