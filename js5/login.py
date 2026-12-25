#!/usr/bin/env python3
"""Run revision 468 against the local JS5 service in isolated Linux namespaces."""
import argparse
from collections import Counter
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT / "recovery"))
from prepare import client_jar, digest, require
from cache import STORE, check_disk, prepare


def display_options(visible):
    if not visible:
        xvfb = shutil.which("Xvfb")
        require(xvfb, "Xvfb is required")
        return ["--ro-bind", xvfb, "/tools/Xvfb", "--setenv", "DISPLAY", ":48"], b""
    display = os.environ.get("DISPLAY", "")
    match = re.fullmatch(r":([0-9]+)(?:\.[0-9]+)?", display)
    require(match, "Visible mode needs a local X11 DISPLAY such as :0")
    endpoint = f"/tmp/.X11-unix/X{match[1]}"
    # Forward only the selected display, with its cookie in private tmpfs.
    auth = subprocess.check_output(["xauth", "extract", "-", display], timeout=5)
    return ["--ro-bind", endpoint, endpoint, "--setenv", "DISPLAY", display,
            "--ro-bind-data", "0", "/tools/Xauthority", "--setenv", "XAUTHORITY", "/tools/Xauthority"], auth


def launch(jar, out, mode, home=None):
    jdk = Path(os.environ["JAVA_HOME"]).resolve()
    conf = []
    if (jdk / "conf").is_symlink():
        conf = ["--ro-bind", (jdk / "conf").resolve(), "/etc/java21-openjdk"]
    display, auth = display_options(mode == "visible")
    # X11 looks up local display authorization by hostname.
    hostname = socket.gethostname() if mode == "visible" else "client-test"
    out.mkdir(mode=0o700)
    if home is None:
        home = out / "home"
        home.mkdir(mode=0o700)
    store = [] if mode == "probe" else ["--ro-bind", STORE, "/tools/store"]
    limit = {"probe": "25", "visible": "300"}.get(mode, "220")
    print(out.relative_to(ROOT), flush=True)
    before = digest(jar)
    subprocess.run([
        "timeout", "-k", "2", limit, "bwrap", "--unshare-all", "--hostname", hostname,
        "--die-with-parent", "--new-session", "--clearenv",
        "--ro-bind", "/usr", "/usr", "--symlink", "usr/bin", "/bin",
        "--symlink", "usr/lib", "/lib", "--symlink", "usr/lib", "/lib64",
        "--dev", "/dev", "--proc", "/proc", "--tmpfs", "/tmp", "--bind", home, "/tmp/home",
        "--ro-bind", "/etc/fonts", "/etc/fonts", "--ro-bind", jdk, "/jdk", *conf, *display,
        "--ro-bind", HERE / "Screen.java", "/tools/Screen.java",
        "--ro-bind", HERE / "session.py", "/tools/session.py",
        "--ro-bind", HERE / "build/libs/js5.jar", "/tools/js5.jar",
        "--ro-bind", jar, "/tools/client.jar", *store,
        "--bind", out, "/run", "--chdir", "/run",
        "--setenv", "HOME", "/tmp/home", "--setenv", "LC_ALL", "C.UTF-8",
        "--setenv", "PATH", "/tools:/jdk/bin:/usr/bin",
        "--", "python3", "-I", "-B", "/tools/session.py", mode,
    ], input=auth, check=True)
    require(digest(jar) == before, "Client JAR changed")


def review(out, home, cold=None):
    lines = (out / "service.log").read_text().splitlines()
    require(lines[1:4] == ["handshake 0f 00 00 01 d4", "status 00", "control 3"],
            f"Unexpected startup in {out}")
    require(lines.count("status 00") == 1 and not any(s.startswith("rejected") for s in lines),
            f"Connection error or retry in {out}")
    require(not re.search(r"error_game_|Exception|Error:", (out / "client.log").read_text()),
            f"Client error in {out}")
    require(len(lines) >= 7 and lines[4] == "request 1 255 255" and
            lines[5].startswith("master ") and lines[6] == "sent 1 255 255 136",
            "Missing initial priority master")
    wire = bytes.fromhex(lines[5][7:])
    require(sha256(wire[8:]).hexdigest() ==
            "1ac028460d2b64f68a4ff5ac8cc55389e75b9eed535ab05ce68c827018b0037c",
            "Master table differs from cache 633")
    require(sha256(wire).hexdigest() ==
            "dcdcbed9b8a735d0bd11d1602e3ff97159ff176f58ce9560e0842e230e04aa48",
            "Master framing mismatch")

    requests = [tuple(map(int, line.split()[1:])) for line in lines if line.startswith("request ")]
    responses = [tuple(map(int, line.split()[1:])) for line in lines if line.startswith("sent ")]
    require(Counter(requests) == Counter(row[:3] for row in responses),
            f"Unanswered or unsolicited transfers in {out}")
    keys = Counter((a, g) for _, a, g in requests)
    require(keys.pop((255, 255)) == 1, "Unexpected repeated master")
    indexes = {g for a, g in keys if a == 255}
    if cold is None:
        require(indexes == set(range(16)) and any(a != 255 for a, g in keys),
                "Missing cold index or group downloads")
    else:
        require(sum(keys.values()) < sum(cold.values()), "No reduction in warm transfers")
    check_disk(home, keys if cold is None else cold.keys() | keys.keys())
    for name in ("loading", "welcome", "settled", "form", "returned"):
        require((out / f"{name}.png").is_file(), f"Missing {name} capture in {out}")

    summary = json.loads((out / "timing.json").read_text())
    summary.update(controls=sum(line.startswith("control ") for line in lines),
                   priority=sum(p == 1 for p, _, _ in requests),
                   normal=sum(p == 0 for p, _, _ in requests),
                   master=1, indexes=sum(n for (a, _), n in keys.items() if a == 255),
                   groups=sum(n for (a, _), n in keys.items() if a != 255),
                   response_bytes=sum(n for _, _, _, n in responses),
                   status_bytes=1, state="welcome > empty form > welcome")
    if cold is not None:
        summary["repeat_transfers"] = sum((cold & keys).values())
    (out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary), flush=True)
    return keys


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--label", required=True, help="fresh scratch directory name")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--probe", action="store_true", help="only check the reply and first request")
    mode.add_argument("--visible", choices=["reference", "rebuilt"], help="show one client on local X11")
    args = parser.parse_args()
    require(re.fullmatch("[a-z][a-z0-9-]{0,45}", args.label), "Invalid scratch label")
    require(os.geteuid() != 0, "Run as an unprivileged user")
    require(os.environ.get("JAVA_HOME"), "Set JAVA_HOME to the JDK 21 installation")
    os.umask(0o077)
    clients = {"reference": client_jar(), "rebuilt": ROOT / "build/libs/client-468.jar"}
    require(clients["rebuilt"].is_file() and (HERE / "build/libs/js5.jar").is_file(),
            "Run ./gradlew clean build first")
    base = ROOT / ".ai/tmp/deob468" / args.label
    require(base.resolve() == base and not base.exists(), "Choose a fresh --label")
    base.mkdir(parents=True, mode=0o700)
    if args.visible:
        prepare()
        launch(clients[args.visible], base / args.visible, "visible")
        return
    for name, jar in clients.items():
        launch(jar, base / f"probe-{name}", "probe")
    if args.probe:
        return
    prepare()
    for name, jar in clients.items():
        home = base / f"home-{name}"
        home.mkdir(mode=0o700)
        cold = base / f"cold-{name}"
        warm = base / f"warm-{name}"
        launch(jar, cold, "cold", home)
        downloads = review(cold, home)
        launch(jar, warm, "warm", home)
        review(warm, home, downloads)


if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError as error:
        raise SystemExit(f"Isolated launch failed with status {error.returncode}. Check the run logs.")
    except (OSError, ValueError, subprocess.TimeoutExpired) as error:
        raise SystemExit(str(error))
