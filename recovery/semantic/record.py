"""One read-only recorder and client, launched together by recovery/loopback.py."""
from contextlib import contextmanager
from itertools import zip_longest
import os
from pathlib import Path
import resource
import socket
import subprocess
import time

ENDPOINT = ("127.0.0.1", 40001)
EXPECTED = bytes([15]) + (468).to_bytes(4, "big")  # client.h(I)V @222-246


def check_request(data):
    for offset, (want, got) in enumerate(zip_longest(EXPECTED, data)):
        if got is None:
            raise ValueError(f"Truncated request at offset {offset}")
        if want is None:
            raise ValueError(f"Unexpected byte at offset {offset}")
        if got != want:
            raise ValueError(f"Mismatch at offset {offset}, expected {want:02x}, got {got:02x}")


def read_request(connection, deadline):
    data = bytearray()
    while len(data) < len(EXPECTED):
        remaining = deadline - time.monotonic()
        try:
            if remaining <= 0:
                raise TimeoutError
            connection.settimeout(remaining)
            chunk = connection.recv(len(EXPECTED) - len(data))
        except TimeoutError:
            raise TimeoutError(f"Timed out at request offset {len(data)}") from None
        if not chunk:
            break
        data.extend(chunk)
    return bytes(data)


@contextmanager
def running(command, log):
    with open(log, "xb") as output, subprocess.Popen(
        command, stdout=output, stderr=subprocess.STDOUT
    ) as process:
        try:
            yield
        finally:
            process.terminate()
            try:
                process.wait(timeout=2)
            except subprocess.TimeoutExpired:
                process.kill()


def record():
    # Fail closed before binding or starting Java, even if invoked by mistake.
    dev = Path("/proc/net/dev").read_text()
    route = Path("/proc/net/route").read_text()
    if (os.geteuid() == 0 or socket.gethostname() != "client-test"
            or [name for _, name in socket.if_nameindex()] != ["lo"]
            or len(route.splitlines()) != 1 or any(Path("/tmp/home").iterdir())):
        raise SystemExit("Expected an isolated client namespace and fresh home")
    Path("network.txt").write_text(dev + route)
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    Path("/tmp/.X11-unix").mkdir(mode=0o1777)
    display = ["Xvfb", ":48", "-extension", "GLX", "-nolisten", "tcp", "-noreset",
               "-nocursor", "-screen", "0", "1600x600x24"]
    client = ["java", "-Duser.home=/tmp/home", "-Xverify:all", "-cp", "/run/client.jar",
              "client", "1", "local", "live", "lowmem", "free", "english", "game0"]
    with running(display, "display.log"), socket.socket() as listener:
        for _ in range(50):
            if subprocess.run(["xdpyinfo"], stdout=subprocess.DEVNULL,
                              stderr=subprocess.DEVNULL, timeout=1).returncode == 0:
                break
            time.sleep(0.1)
        else:
            raise TimeoutError("Xvfb did not become ready")
        listener.bind(ENDPOINT)
        listener.listen(1)  # Ready before launching the only possible client.
        listener.settimeout(12)
        with running(client, "client.log"):
            try:
                connection, _ = listener.accept()
            except TimeoutError:
                raise TimeoutError("Timed out waiting for the client connection") from None
            listener.close()
            with connection:
                data = read_request(connection, time.monotonic() + 3)
    Path("request.bin").write_bytes(data)


if __name__ == "__main__":
    try:
        record()
    except (OSError, subprocess.TimeoutExpired) as error:
        raise SystemExit(str(error))
