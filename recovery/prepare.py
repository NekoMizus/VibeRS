#!/usr/bin/env python3
"""Replay the verified 468 recovery in new scratch space. Never replace edited sources."""
import argparse
from collections import defaultdict
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
LOCAL = ROOT / ".ai/deob468/local"
TOOLS = json.loads((HERE / "tools.lock.json").read_text())
ORIGINAL = "584fe24ecfe00981ce19445751d316f2a33d3bffa3bfe8a21cbf11b0fe45d12f"
RAW = "10cffc243f0c10f4d341a4f0e62790c9487b9906e7a0dfd5df0c83fdccd9cfed"
REPAIRED = "1baad5c409e2ee9e6ba90d2dc68f130840c9a1ad51c34fac52553d2393db786f"
FLAGS = ["--folder", "--thread-count=2", "--decompiler-comments=true",
         "--skip-extra-files=true", "--remove-synthetic=false", "--decompile-java4=false"]


def require(ok, message):
    if not ok:
        raise SystemExit(message)


def digest(path):
    h = sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1048576), b""):
            h.update(block)
    return h.hexdigest()


def tree(path):
    h = sha256()
    for file in sorted(path.rglob("*.java")):
        h.update(file.relative_to(path).as_posix().encode() + b"\0" + bytes.fromhex(digest(file)))
    return h.hexdigest()


def tool(name, fetch):
    spec = TOOLS[name]
    path = LOCAL / "tools" / spec["file"]
    if fetch and not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        part = path.with_suffix(path.suffix + ".part")
        with part.open("xb") as stream:
            try:
                subprocess.run(["curl", "--disable", "--proto", "=https", "--proto-redir", "=https",
                                "--fail", "--location", "--max-time", "240", "--max-filesize", "188743680",
                                spec["url"]], stdout=stream, check=True)
                require(digest(part) == spec["sha256"], f"Failed download check for {name}")
                os.link(part, path)
            finally:
                part.unlink(missing_ok=True)
    require(path.is_file() and not path.is_symlink(), f"Missing {name}. Provide {path} or use --fetch")
    require(digest(path) == spec["sha256"], f"Unexpected digest for {name}")
    return path


def wrapper(fetch):
    target = ROOT / "gradle/wrapper/gradle-wrapper.jar"
    expected = TOOLS["gradle"]["wrapper_sha256"]
    if not target.exists():
        with ZipFile(tool("gradle", fetch)) as distribution:
            jar = distribution.read("gradle-8.14.5/lib/plugins/gradle-wrapper-main-8.14.5.jar")
        with ZipFile(BytesIO(jar)) as nested:
            data = nested.read("gradle-wrapper.jar")
        require(sha256(data).hexdigest() == expected, "Wrong embedded wrapper")
        with target.open("xb") as stream:
            stream.write(data)
    require(digest(target) == expected, "Wrong Gradle wrapper")


def client_jar():
    originals = list((ROOT / ".ai/original").glob("runescape-*.jar"))
    require(len(originals) == 1, "Provide one runescape-*.jar in .ai/original/")
    original = originals[0]
    require(original.is_file() and not original.is_symlink() and digest(original) == ORIGINAL,
            "Expected the supplied 468 client #31163")
    return original


def static_writes(listing):
    """Read local PUTSTATIC order from the named intermediate, without executing it."""
    writes = defaultdict(list)
    active = False
    for line in listing.splitlines():
        if match := re.match(r"^(?:\w+ )*(?:class|interface) (\w+)\b", line):
            owner = match[1]
        if re.match(r"^  \S", line):
            active = line == "  static {};"
        if active and (match := re.search(r"putstatic\s+#\d+\s+// Field (field\d+):", line)):
            writes[owner].append(match[1])
    return writes


# Limited to Vineflower's pinned spelling of field initializers in this exact source tree.
INLINE = re.compile(r"^(   (?:\w+ )*static [^;=\n]+? (field\d+)) = (.*?);$", re.M | re.S)
UPDATE = re.compile(r"((?:(?:this|class\d+|var\d+)\.)?(?:field|var)\d+\[[^;=\n]+?\])"
                    r" = (\(short\)\()?\1 ([-+*|]) ([^;\n]+);")


def initializers(source, writes):
    expressions = {m[2]: m[3] for m in INLINE.finditer(source)}
    order = writes[:len(expressions)]
    require(sorted(order) == sorted(expressions), "Unexpected static initializer shape")
    if order == list(expressions):
        return source
    # Leave declarations in place. The five pre-existing static blocks run after this prefix.
    stripped = INLINE.sub(r"\1;", source)
    body = "".join(f"      {name} = {expressions[name]};\n" for name in order)
    pos = stripped.index("\n\n", stripped.index(" {\n", stripped.index("@ObfuscatedName")))
    return stripped[:pos] + "\n\n   static {\n" + body + "   }" + stripped[pos:]


# In these exact methods javap showed int operations without a narrowing instruction.
# Select declarations only, never parameters or array elements.
WIDE = {
    6: [56, 57, 58, 60, 61, 69], 24: [21], 35: [1], 46: [41],
    56: [18], 63: [2], 65: [48, 49, 50], 73: [41, 83, 80, 81, 42, 43, 87, 46, 88, 99],
    87: [1], 94: [2], 99: [2], 104: [22], 117: [0], 121: [18, 19], 122: [16],
    145: [8], 147: [12, 13], 148: [14], 150: [6, 7],
}


def numeric_types(stem, text):
    numbers = WIDE.get(int(stem[5:])) if stem.startswith("class") else None
    if numbers:
        ids = "|".join(map(str, numbers))
        text, count = re.subn(r"\b(?:byte|short) (var(?:" + ids + r"))(?= = |;)", r"int \1", text)
        require(count == len(numbers), f"Unexpected numeric locals in {stem}")
    if stem == "class32":
        text = text.replace("byte var3 = 1;", "int var3 = 1;")
    if stem == "class35":
        text = text.replace("var1 = (byte)(class93.method733()", "var1 = (class93.method733()")
    if stem == "class104":
        text = text.replace("int var22 = (byte)var21;", "int var22 = var21;")
    if stem == "class15":
        text = text.replace("5.493164E-4F", "5.4931640625E-4")
    if stem == "class90":
        text = text.replace("1.2207031E-4F", "1.220703125E-4")
    return text


def repair(raw, output, writes):
    output.mkdir()
    changed = 0
    updates = 0

    def compound(match):
        nonlocal updates
        target, narrow, op, value = match.groups()
        # Only the 53 sites where DUP2 preserves the array and index. le.y reads the
        # array twice. The coordinate transforms apply division/shift after multiplication.
        if target.startswith("this.field1870") or (op == "*" and not target.startswith(("field1288", "field2142"))):
            return match[0]
        updates += 1
        if narrow:
            value = value.removesuffix(")")
        return f"{target} {op}= {value};"

    for path in sorted(raw.glob("*.java")):
        source = path.read_text(encoding="utf-8")
        text = initializers(source, writes[path.stem])
        changed += text != source
        if path.name == "class87.java":
            # md.a(String) @6-17 throws the Error whose cause was just attached.
            text = text.replace("throw new NoClassDefFoundError().initCause(var2);",
                                "NoClassDefFoundError var3 = new NoClassDefFoundError();\n"
                                "         var3.initCause(var2);\n         throw var3;")
        # The original diagnostic builders call append(char), never append(int) for these literals.
        text = re.sub(r"throw (?:class98\.)?method767\([^;]+;",
                      lambda m: m[0].replace("+ 44", "+ ','").replace("+ 41", "+ ')'"), text)
        text = UPDATE.sub(compound, text)
        text = numeric_types(path.stem, text)
        (output / path.name).write_text(text, encoding="utf-8", newline="\n")
    require(changed == 117, f"Expected 117 reordered initializers, got {changed}")
    require(updates == 53, f"Expected 53 compound array updates, got {updates}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--label", default="replay", help="fresh scratch directory name")
    parser.add_argument("--fetch", action="store_true", help="allow pinned tool downloads")
    args = parser.parse_args()
    os.umask(0o077)
    require(re.fullmatch("[a-z][a-z0-9-]{0,60}", args.label), "Invalid scratch label")
    original = client_jar()
    work = ROOT / ".ai/tmp/deob468" / args.label
    dest = LOCAL / "client/src/main/java"
    for folder in (work, dest, LOCAL / "tools"):
        require(folder.resolve() == folder, "Symlink in working directories")
    require("JAVA_HOME" in os.environ, "Set JAVA_HOME to a full JDK 21")
    java = Path(os.environ["JAVA_HOME"]).resolve() / "bin"
    version = subprocess.check_output([java / "javac", "-version"], text=True).strip()
    require(version.startswith("javac 21."), "Select a full JDK 21")
    require(not work.exists(), "Use a fresh --label")
    wrapper(args.fetch)
    lostcity = tool("lostcity", args.fetch)
    vf = tool("vineflower", args.fetch)
    work.mkdir(parents=True)
    shutil.copyfile(original, work / "input.jar")
    require(digest(work / "input.jar") == ORIGINAL, "Input changed")
    shutil.copyfile(HERE / "deob.toml", work / "deob.toml")
    raw = work / "source"
    raw.mkdir()
    for log, command in [
        ("transform.log", [java / "java", "-Xmx2g", "-jar", lostcity]),
        ("decompile.log", [java / "java", "-Xmx2g", "-jar", vf, *FLAGS, "input-deob.jar", raw]),
    ]:
        with (work / log).open("xb") as stream:
            subprocess.run(command, cwd=work, stdout=stream, stderr=subprocess.STDOUT,
                           check=True, timeout=600)
        messages = (work / log).read_text()
        require(not re.search(r"Unknown transformer|ERROR:|WARN:", messages), f"Review {work / log}")
        if log == "transform.log":
            applied = re.findall(r"- Applying (\w+) transformer", messages)
            require(applied == ["OpaquePredicatePort", "MonitorPort", "AnnotateObfuscatedNames", "UniqueRenamer"],
                    "Unexpected transform sequence")
    require(tree(raw) == RAW, "Unreviewed decompiler output. Inspect the trial before applying repairs")
    with ZipFile(work / "input-deob.jar") as jar:
        names = [n[:-6] for n in jar.namelist() if n.endswith(".class")]
    listing = subprocess.check_output([java / "javap", "-p", "-c", "-classpath", "input-deob.jar", *names],
                                      cwd=work, timeout=120, text=True)
    candidate = work / "repaired"
    repair(raw, candidate, static_writes(listing))
    result = tree(candidate)
    require(result == REPAIRED, "Recovered sources differ from the reviewed tree")
    require(digest(original) == ORIGINAL, "Original changed")
    if dest.exists():
        require(tree(dest) == result, f"Private sources differ. Retained candidate at {candidate}")
    else:
        shutil.copytree(candidate, dest)
    print(f"{version}, recovered 160 classes and annotation helper, source SHA-256 {result}")


if __name__ == "__main__":
    main()
