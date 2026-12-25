"""Run inside the namespace created by login.py."""
from contextlib import ExitStack, contextmanager
import json
import os
from pathlib import Path
import resource
import socket
import subprocess
import sys
import time

HOME = Path("/tmp/home")
CACHE = HOME / ".jagex_cache_32/runescape"
LOG = Path("service.log")
CLIENT = ["java", "-Duser.home=/tmp/home", "-Xverify:all", "-cp", "/tools/client.jar",
          "client", "1", "local", "live", "lowmem", "free", "english", "game0"]


@contextmanager
def running(command, log, stdin=subprocess.DEVNULL):
    with Path(log).open("xb") as output, subprocess.Popen(
        command, stdin=stdin, stdout=output, stderr=subprocess.STDOUT
    ) as process:
        try:
            yield process
        finally:
            process.terminate()
            try:
                process.wait(timeout=2)
            except subprocess.TimeoutExpired:
                process.kill()


def wait_ready(process, ready, name):
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline and process.poll() is None:
        if ready():
            return
        time.sleep(0.05)
    raise SystemExit(f"{name} did not become ready")


def display_ready():
    return subprocess.run(["xdpyinfo"], stdout=subprocess.DEVNULL,
                          stderr=subprocess.DEVNULL, timeout=1).returncode == 0


def settle(game, server, observer, start):
    last = None
    changed = start
    while time.monotonic() - start < 180:
        if any(process.poll() is not None for process in (server, game, observer)):
            raise SystemExit("Premature exit, see service.log, client.log and screen.log")
        progress = (LOG.stat().st_size, [(p.name, p.stat().st_mtime_ns)
                                        for p in sorted(CACHE.glob("main_file_cache.*"))])
        if progress != last or not Path("welcome.png").exists():
            last = progress
            changed = time.monotonic()
        elif time.monotonic() - changed >= 3:
            return time.monotonic() - start
        time.sleep(0.25)
    raise SystemExit("Transfers did not settle")


def interact(server):
    watch = Path("screen.log")
    with running(["java", "/tools/Screen.java"], watch, stdin=subprocess.PIPE) as observer:
        wait_ready(observer, lambda: "watching" in watch.read_text(), "Screen observer")
        start = time.monotonic()
        launch_ms = time.time_ns() // 1_000_000
        with running(CLIENT, "client.log") as game:
            elapsed = settle(game, server, observer, start)
            observer.communicate(input=b"\x01", timeout=17)
            print(watch.read_text(), end="", flush=True)
            if observer.returncode or game.poll() is not None or server.poll() is not None:
                raise SystemExit("Screen interaction failed")
            duration = time.monotonic() - start
    welcome_ms = next(int(line.split()[2]) for line in watch.read_text().splitlines()
                      if line.startswith("welcome "))
    timing = {"welcome_s": (welcome_ms - launch_ms) / 1000, "settled_s": round(elapsed, 3),
              "elapsed_s": round(duration, 3)}
    Path("timing.json").write_text(json.dumps(timing) + "\n")


def run(mode):
    dev = Path("/proc/net/dev").read_text()
    route = Path("/proc/net/route").read_text()
    if (os.geteuid() == 0 or (mode != "visible" and socket.gethostname() != "client-test")
            or [name for _, name in socket.if_nameindex()] != ["lo"]
            or len(route.splitlines()) != 1):
        raise SystemExit("Expected an isolated, unprivileged loopback namespace")
    if mode == "warm":
        if not (CACHE / "main_file_cache.dat2").stat().st_size:
            raise SystemExit("Expected the preceding cold cache")
    elif any(HOME.iterdir()):
        raise SystemExit("Expected a fresh home")
    Path("network.txt").write_text(dev + route)
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    service = ["java", "-jar", "/tools/js5.jar", "--probe" if mode == "probe" else "/tools/store"]
    with ExitStack() as stack:
        if mode != "visible":
            Path("/tmp/.X11-unix").mkdir(mode=0o1777)
            display = ["Xvfb", ":48", "-extension", "GLX", "-nolisten", "tcp", "-noreset",
                       "-nocursor", "-screen", "0", "1600x600x24"]
            screen = stack.enter_context(running(display, "display.log"))
            wait_ready(screen, display_ready, "Xvfb")
        else:
            subprocess.run(["xdpyinfo"], stdout=subprocess.DEVNULL, timeout=2, check=True)
        server = stack.enter_context(running(service, LOG))
        wait_ready(server, lambda: "ready 127.0.0.1:40001" in LOG.read_text(), "JS5")
        if mode == "probe":
            with running(CLIENT, "client.log"):
                status = server.wait(timeout=16)
                print(LOG.read_text(), end="")
                if status:
                    raise SystemExit("JS5 probe failed")
        elif mode == "visible":
            print("Close the client to finish. Do not enter credentials.", flush=True)
            with running(CLIENT, "client.log") as game:
                if game.wait():
                    raise SystemExit("Client exited with an error, see client.log")
        else:
            interact(server)


if __name__ == "__main__":
    run(sys.argv[1])
