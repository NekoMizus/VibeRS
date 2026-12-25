#!/usr/bin/env python3
"""Compare the first JS5 write from each 468 client in separate offline namespaces."""
import argparse
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

sys.dont_write_bytecode = True
from prepare import HERE, ROOT, client_jar, digest, require
from semantic.record import EXPECTED, check_request


def capture(jar, label):
    out = ROOT / ".ai/tmp/deob468" / label
    require(out.resolve() == out and not out.exists(), "Choose a fresh --label")
    out.mkdir(parents=True, mode=0o700)
    copy = out / "client.jar"
    shutil.copyfile(jar, copy)
    require(digest(copy) == digest(jar), "Launch copy changed")
    jdk = Path(os.environ["JAVA_HOME"]).resolve()
    conf = []
    if (jdk / "conf").is_symlink():
        conf = ["--ro-bind", (jdk / "conf").resolve(), "/etc/java21-openjdk"]
    xvfb = shutil.which("Xvfb")
    require(xvfb, "Xvfb is required")
    # Keep the Phase 1 refusal check independent. As in isolated.sh, the only
    # writable host directory exposed to this launch is its fresh scratch area.
    subprocess.run([
        "timeout", "-k", "2", "25", "bwrap", "--unshare-all", "--hostname", "client-test",
        "--die-with-parent", "--new-session", "--clearenv",
        "--ro-bind", "/usr", "/usr", "--symlink", "usr/bin", "/bin",
        "--symlink", "usr/lib", "/lib", "--symlink", "usr/lib", "/lib64",
        "--dev", "/dev", "--proc", "/proc", "--tmpfs", "/tmp", "--dir", "/tmp/home",
        "--ro-bind", "/etc/fonts", "/etc/fonts", "--ro-bind", jdk, "/jdk", *conf,
        "--ro-bind", xvfb, "/tools/Xvfb",
        "--ro-bind", HERE / "semantic/record.py", "/tests/record.py",
        "--bind", out, "/run", "--ro-bind", copy, "/run/client.jar", "--chdir", "/run",
        "--setenv", "HOME", "/tmp/home", "--setenv", "LC_ALL", "C.UTF-8",
        "--setenv", "PATH", "/tools:/jdk/bin:/usr/bin", "--setenv", "DISPLAY", ":48",
        "--", "python3", "-I", "-B", "/tests/record.py",
    ], check=True)
    require(digest(copy) == digest(jar), "Launch copy changed")
    with (out / "request.bin").open("rb") as trace:
        return trace.read(len(EXPECTED) + 1)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--label", default="loopback", help="fresh scratch name prefix")
    label = parser.parse_args().label
    require(re.fullmatch("[a-z][a-z0-9-]{0,45}", label), "Invalid scratch prefix")
    require(os.geteuid() != 0, "Run as an unprivileged user")
    require(os.environ.get("JAVA_HOME"), "Set JAVA_HOME to the JDK 21 installation")
    os.umask(0o077)
    original = client_jar()
    rebuilt = ROOT / "build/libs/client-468.jar"
    require(rebuilt.is_file(), "Run ./gradlew clean build first")
    for kind, jar in [("reference", original), ("rebuilt", rebuilt)]:
        print(f"Recording {kind} in {label}-{kind}", flush=True)
        data = capture(jar, f"{label}-{kind}")
        check_request(data)
        print(f"{kind} matched {data.hex(' ')}")
    print("Both clients matched the predicted five-byte JS5 handshake")


if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError as error:
        if error.returncode in (124, 137):
            raise SystemExit("Isolated capture exceeded its 25-second deadline")
        raise SystemExit(f"Isolated capture failed with status {error.returncode}")
    except (OSError, ValueError) as error:
        raise SystemExit(str(error))
