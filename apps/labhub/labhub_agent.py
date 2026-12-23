#!/usr/bin/env python3
"""labhub agent: runs on every lab machine.

Registers once with the lab key, then polls the server and executes only the
commands in its own local whitelist. The server never sends a command line:
it sends a command name, and this file decides what that name means. If the
server is compromised or spoofed, the worst it can ask for is one of these.

Config: /etc/labhub/agent.json
  {"server": "http://10.0.0.5:8099", "lab_key": "...", "room": "A", "interval": 15}
"""

import argparse
import json
import os
import platform
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request

VERSION = "0.1.0"
DEFAULT_CONFIG = "/etc/labhub/agent.json"
STATE_DIR = os.environ.get("LABHUB_AGENT_STATE", "/var/lib/labhub-agent")

# Local whitelist: command name -> argv. Deliberately duplicated from the
# server so the server cannot widen it.
COMMANDS = {
    "info": ["sh", "-c", "hostname; uptime; free -m | head -2; df -h / | tail -1"],
    "lock": ["loginctl", "lock-sessions"],
    "logout": ["pkill", "-KILL", "-u", "*"],
    "reboot": ["systemctl", "reboot"],
    "shutdown": ["systemctl", "poweroff"],
    "apt-update": ["apt-get", "update"],
    "apt-upgrade": ["apt-get", "-y", "dist-upgrade"],
    "mirror-refresh": ["systemctl", "start", "lab-mirror-refresh.service"],
    "clean-temp": ["sh", "-c", "rm -rf /tmp/* /var/tmp/* 2>/dev/null || true"],
}

ALLOWED_EXIT_AS_ROOT = {"reboot", "shutdown", "apt-update", "apt-upgrade",
                        "mirror-refresh", "lock", "logout", "clean-temp"}


def load_config(path):
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def token_path(state_dir=None):
    return os.path.join(state_dir or STATE_DIR, "token")


def read_token(state_dir=None):
    try:
        with open(token_path(state_dir), encoding="utf-8") as handle:
            return handle.read().strip()
    except OSError:
        return ""


def write_token(token, state_dir=None):
    state_dir = state_dir or STATE_DIR
    os.makedirs(state_dir, exist_ok=True)
    path = token_path(state_dir)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(token)
    os.chmod(path, 0o600)


def inventory():
    info = {"os": platform.platform(), "user": ""}
    try:
        with open("/proc/meminfo", encoding="utf-8") as handle:
            for line in handle:
                if line.startswith("MemTotal:"):
                    info["ram_mb"] = int(line.split()[1]) // 1024
                    break
    except OSError:
        pass
    try:
        usage = shutil.disk_usage("/")
        info["disk_free_mb"] = usage.free // (1024 * 1024)
    except OSError:
        pass
    try:
        with open("/etc/os-release", encoding="utf-8") as handle:
            for line in handle:
                if line.startswith("PRETTY_NAME="):
                    info["os"] = line.split("=", 1)[1].strip().strip('"')
                    break
    except OSError:
        pass
    try:
        out = subprocess.run(["who"], capture_output=True, text=True, timeout=5)
        users = [line.split()[0] for line in out.stdout.splitlines() if line.strip()]
        info["user"] = users[0] if users else ""
    except (OSError, subprocess.SubprocessError):
        pass
    return info


def post(url, payload, headers=None):
    data = json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(url, data=data, method="POST",
                                     headers={"Content-Type": "application/json",
                                              **(headers or {})})
    with urllib.request.urlopen(request, timeout=20) as response:
        return json.loads(response.read().decode("utf-8"))


def register(config, state_dir=None):
    payload = {"hostname": platform.node() or "unknown",
               "room": config.get("room", ""),
               "info": inventory()}
    result = post(config["server"].rstrip("/") + "/api/agent/register", payload,
                  {"X-Lab-Key": config["lab_key"]})
    write_token(result["token"], state_dir)
    return result["token"]


def create_account(provision):
    """Create one student account locally. Only a root agent may do this."""
    username = provision.get("username") or ""
    if not username.replace("-", "").replace("_", "").isalnum():
        return False, "refused: invalid username"
    if os.geteuid() != 0:
        return False, "refused: creating accounts needs root"
    existing = subprocess.run(["id", "-u", username], capture_output=True, text=True)
    if existing.returncode == 0:
        return True, "already exists"
    argv = ["useradd", "-m", "-s", "/bin/bash", "-c", provision.get("full_name") or username,
            username]
    completed = subprocess.run(argv, capture_output=True, text=True, timeout=60)
    return completed.returncode == 0, (completed.stdout + completed.stderr)[-2000:]


def run_command(kind):
    argv = COMMANDS.get(kind)
    if not argv:
        return 127, "refused: command not in local whitelist"
    if kind in ALLOWED_EXIT_AS_ROOT and os.geteuid() != 0:
        return 126, "refused: %s needs root" % kind
    try:
        completed = subprocess.run(argv, capture_output=True, text=True, timeout=600)
        return completed.returncode, (completed.stdout + completed.stderr)[-6000:]
    except subprocess.TimeoutExpired:
        return 124, "timeout"
    except (OSError, subprocess.SubprocessError) as exc:
        return 125, str(exc)


def main(argv=None):
    parser = argparse.ArgumentParser(description="labhub agent")
    parser.add_argument("--config", default=DEFAULT_CONFIG)
    parser.add_argument("--once", action="store_true", help="one poll cycle, then exit")
    parser.add_argument("--dry-run", action="store_true", help="do not execute commands")
    args = parser.parse_args(argv)

    config = load_config(args.config)
    server = config["server"].rstrip("/")
    interval = int(config.get("interval", 15))
    state_dir = config.get("state_dir", STATE_DIR)
    token = read_token(state_dir)

    if not token:
        token = register(config, state_dir)
        print("registered with %s" % server)

    while True:
        headers = {"X-Agent-Token": token}
        try:
            result = post(server + "/api/agent/poll", {"info": inventory()}, headers)
        except urllib.error.HTTPError as exc:
            if exc.code == 403:
                print("token rejected, re-registering")
                token = register(config, state_dir)
                continue
            print("poll failed: %s" % exc)
            if args.once:
                return 1
            time.sleep(interval)
            continue
        except (urllib.error.URLError, OSError) as exc:
            print("server unreachable: %s" % exc)
            if args.once:
                return 1
            time.sleep(interval)
            continue

        for provision in result.get("provisions", []):
            if args.dry_run:
                print("would create account: %s" % provision.get("username"))
                continue
            ok, detail = create_account(provision)
            print("account %s -> %s (%s)" % (provision.get("username"), "ok" if ok else "failed", detail))
            try:
                post(server + "/api/agent/provision-result",
                     {"provision_id": provision["id"], "ok": ok}, headers)
            except (urllib.error.URLError, OSError) as exc:
                print("could not report provision result: %s" % exc)

        for command in result.get("commands", []):
            kind = command.get("kind")
            if args.dry_run:
                print("would run: %s" % kind)
                continue
            rc, output = run_command(kind)
            print("%s -> rc=%d" % (kind, rc))
            try:
                post(server + "/api/agent/result",
                     {"command_id": command["id"], "rc": rc, "output": output}, headers)
            except (urllib.error.URLError, OSError) as exc:
                print("could not report result: %s" % exc)

        if args.once:
            return 0
        time.sleep(interval)


if __name__ == "__main__":
    sys.exit(main())
