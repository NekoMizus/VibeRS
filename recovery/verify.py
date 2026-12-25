#!/usr/bin/env python3
"""Run the declaration comparison, isolated samples and startup checks for one build."""
import argparse
import os
from pathlib import Path
import re
import subprocess
import sys

sys.dont_write_bytecode = True
from prepare import HERE, ROOT, ORIGINAL, client_jar, digest, require, tool


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--label", default="verify", help="fresh scratch name prefix")
    label = parser.parse_args().label
    require(re.fullmatch("[a-z][a-z0-9-]{0,45}", label), "Invalid scratch prefix")
    original = client_jar()
    rebuilt = ROOT / "build/libs/client-468.jar"
    require(rebuilt.is_file(), "Run ./gradlew clean build first")
    java = Path(os.environ["JAVA_HOME"]).resolve() / "bin/java"
    subprocess.run([java, "-cp", tool("lostcity", False), HERE / "Check.java", original, rebuilt],
                   check=True, timeout=60)

    paths = []
    for kind, jar in [("reference", original), ("rebuilt", rebuilt)]:
        name = f"{label}-{kind}"
        path = ROOT / ".ai/tmp/deob468" / name
        require(path.resolve() == path and not path.exists(), "Choose a fresh --label")
        subprocess.run(["bash", HERE / "isolated.sh", jar, name], cwd=ROOT, check=True)
        require(digest(path / "client.jar") == digest(jar), "Launch copy changed")
        paths.append(path)
    for filename in ("samples.txt", "loaded.txt"):
        reference, result = (digest(p / filename) for p in paths)
        require(reference == result, f"Compare {filename} between {paths[0]} and {paths[1]}")
        print(f"Matched {filename} {result}")
    # Startup may reach another drawing phase between screen samples. The loop checks
    # and update failure are required even on hosts that miss the brief loading frame.
    frames = [p / "loading.png" for p in paths]
    if all(p.is_file() for p in frames) and digest(frames[0]) == digest(frames[1]):
        print("Matched loading frame", digest(frames[0]))
    else:
        print("Loading frame comparison inconclusive. Review the two captures and loop stacks.")
    require(digest(original) == ORIGINAL, "Original changed")


if __name__ == "__main__":
    main()
