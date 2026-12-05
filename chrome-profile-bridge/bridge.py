#!/usr/bin/env python3
"""Chrome Native Messaging host and matching local CLI."""
import argparse
import base64
import fcntl
import hashlib
import json
import os
from pathlib import Path
import shutil
import shlex
import signal
import socket
import struct
import sys
import tempfile

ROOT = Path.home() / ".t3-chrome-bridge"
SOCKET = ROOT / "bridge.sock"
HOST = "com.jvroth18.t3_chrome_bridge"
REQUEST_LIMIT = 65536
RESPONSE_LIMIT = 1024 * 1024
REMOTE_ACCESS = "https://remotedesktop.google.com/access"


def encode(value):
    return json.dumps(value).encode()


def exchange(request):
    payload = encode(request)
    sys.stdout.buffer.write(struct.pack("=I", len(payload)) + payload)
    sys.stdout.buffer.flush()
    header = sys.stdin.buffer.read(4)
    if len(header) != 4:
        raise EOFError("Chrome disconnected.")
    size = struct.unpack("=I", header)[0]
    if size > RESPONSE_LIMIT:
        raise ValueError("Response exceeds size limit.")
    return json.loads(sys.stdin.buffer.read(size))


def serve():
    os.umask(0o077)
    with (ROOT / "host.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        SOCKET.unlink(missing_ok=True)
        with socket.socket(socket.AF_UNIX) as listener:
            listener.bind(str(SOCKET))
            listener.listen()
            while True:
                connection, _ = listener.accept()
                with connection:
                    connection.settimeout(5)
                    try:
                        line = connection.makefile("rb").readline(REQUEST_LIMIT)
                        request = json.loads(line)
                    except (OSError, ValueError):
                        continue
                    signal.alarm(20)
                    try:
                        response = exchange(request)
                    finally:
                        signal.alarm(0)
                    try:
                        connection.sendall(encode(response) + b"\n")
                    except OSError:
                        continue


def install():
    source = Path(__file__).resolve().parent
    ROOT.mkdir(mode=0o700, exist_ok=True)
    ROOT.chmod(0o700)
    extension = ROOT / "extension"
    shutil.copytree(source / "extension", extension, dirs_exist_ok=True)
    key = json.loads((extension / "manifest.json").read_text())["key"]
    digest = hashlib.sha256(base64.b64decode(key)).hexdigest()[:32]
    extension_id = digest.translate(str.maketrans("0123456789abcdef", "abcdefghijklmnop"))
    executable = ROOT / "bridge.py"
    shutil.copy2(__file__, executable)
    launcher = ROOT / "host"
    launcher.write_text(f"#!/bin/sh\nexec {shlex.quote(sys.executable)} {shlex.quote(str(executable))} --host\n")
    launcher.chmod(0o700)
    manifests = Path.home() / "Library/Application Support/Google/Chrome/NativeMessagingHosts"
    manifests.mkdir(parents=True, exist_ok=True)
    manifest = {
        "name": HOST,
        "description": "Local T3 Chrome Bridge",
        "path": str(launcher),
        "type": "stdio",
        "allowed_origins": [f"chrome-extension://{extension_id}/"],
    }
    with tempfile.NamedTemporaryFile(dir=manifests, mode="w", delete=False) as file:
        json.dump(manifest, file)
    Path(file.name).replace(manifests / f"{HOST}.json")
    bin_path = Path.home() / ".local/bin"
    bin_path.mkdir(parents=True, exist_ok=True)
    command = bin_path / "t3-chrome"
    command.write_text(f"#!/bin/sh\nexec {shlex.quote(sys.executable)} {shlex.quote(str(executable))} \"$@\"\n")
    command.chmod(0o700)
    print(f"Load unpacked: {extension}\nExtension ID: {extension_id}")


def account_label(site, new_label, forget):
    with (ROOT / "accounts.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        accounts_path = ROOT / "accounts.json"
        accounts = json.loads(accounts_path.read_text()) if accounts_path.exists() else {}
        if forget:
            accounts.pop(site, None)
        elif new_label is not None:
            accounts[site] = new_label.strip()
        else:
            return accounts.get(site)

        with tempfile.NamedTemporaryFile(dir=ROOT, mode="w", delete=False) as file:
            json.dump(accounts, file)
        Path(file.name).replace(accounts_path)
        return accounts.get(site)


def main():
    if sys.argv[1:2] == ["--host"]:
        serve()
        return
    if sys.argv[1:] == ["install"]:
        install()
        return
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("status", "close", "snapshot"):
        commands.add_parser(name)
    commands.add_parser("open").add_argument("url")
    commands.add_parser("click").add_argument("ref")
    typing = commands.add_parser("type")
    typing.add_argument("ref")
    typing.add_argument("text")
    commands.add_parser("view", help="View this Mac's browser remotely")
    signin = commands.add_parser("signin", help="Show the current tab for a remote login")
    labels = signin.add_mutually_exclusive_group()
    labels.add_argument("--account", help="Remember a username or account label for this login site")
    labels.add_argument("--forget-account", action="store_true", help="Remove this site's account label")
    options = parser.parse_args()
    if options.command == "signin":
        if options.account is not None and (
            not options.account.strip()
            or len(options.account) > 150
            or not options.account.isprintable()
        ):
            parser.error("Use a printable account label between 1 and 150 characters.")
        args = []
    else:
        args = [value for key, value in vars(options).items() if key != "command"]
    owner = os.environ.get("T3CODE_THREAD_ID") or "terminal"
    payload = encode({"owner": owner, "command": options.command, "args": args}) + b"\n"
    if len(payload) >= REQUEST_LIMIT:
        parser.error("Request exceeds size limit.")
    try:
        with socket.socket(socket.AF_UNIX) as connection:
            connection.settimeout(3 if options.command == "view" else 25)
            connection.connect(str(SOCKET))
            connection.sendall(payload)
            response = json.loads(connection.makefile("rb").readline(RESPONSE_LIMIT))
    except (OSError, ValueError):
        if options.command != "view":
            raise
        response = {"result": {"tab_focused": False, "bridge_connected": False}}
    if "error" in response:
        parser.exit(1, response["error"] + "\n")
    result = response["result"]
    if options.command == "view":
        result["remote_access"] = REMOTE_ACCESS
        result["next"] = "Connect to this Mac to see and control Chrome."
    if options.command == "signin":
        site = result["site"]
        result["account"] = account_label(site, options.account, options.forget_account)
        result["remote_access"] = REMOTE_ACCESS
        result["next"] = (
            "Connect to this Mac, select the saved login in Chrome, "
            "and leave the tab open for T3."
        )
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, EOFError) as error:
        sys.exit(str(error))
