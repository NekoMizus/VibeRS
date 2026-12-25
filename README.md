# VibeRS

VibeRS recovers the revision 468 Java client from a private copy of the August
2007 gamepack. Both the original and rebuilt clients can reach the interactive
login screen using a local JS5 update service. Accounts and gameplay remain
outside this test.

## Rebuild

Use a full JDK 21, Python 3.10 or newer, Bash and curl. Set `JAVA_HOME` to that
JDK. Place the single complete client JAR matching [record 31163](https://archive.openrs2.org/clients/31163)
under `.ai/original/` with a name matching `runescape-*.jar`. The build reads
the original in place and checks its SHA-256 before copying it to scratch.

```bash
export PATH="$JAVA_HOME/bin:$PATH"
python3 recovery/prepare.py --fetch
./gradlew clean build --no-build-cache --rerun-tasks --console=plain
```

Preparation downloads only checksum-pinned development tools and extracts the
Gradle wrapper JAR. The wrapper may download its pinned distribution on first
use. Subsequent builds can use `./gradlew clean build --offline`. Preparation
is only needed to recreate or verify the source tree. For another replay, omit
`--fetch` if tools are cached and choose a fresh label with `--label replay-two`.

| Output | Location |
| --- | --- |
| Recovered Java with mechanical names | `.ai/deob468/local/client/src/main/java/` |
| Original and recovered names with JVM descriptors | `build/reports/map.tsv` |
| Standalone client with original runtime names | `build/libs/client-468.jar` |
| Local Java 21 update service | `js5/build/libs/js5.jar` |

## Open the login screen

Add the supplied [cache 633](https://archive.openrs2.org/caches/runescape/633)
ZIP under `.ai/original/` as `cache-*.zip`. On Linux with
[the isolation tools and a trusted X11 display](js5/README.md#setup), run
from the project root with a fresh label.

```bash
python3 js5/login.py --visible rebuilt --label window
```

Select **Existing User**, then **Cancel**. Leave both fields empty. Close
the window to stop. Use `--visible reference` for the original client.
The [JS5 guide](js5/README.md) covers the automated cold and warm runs,
protocol checks and request counts.

## Verify startup

On an unprivileged Linux account with the [isolation prerequisites](recovery/README.md#isolated-comparison),
run the following from the project root.

```bash
python3 recovery/verify.py --label verify
```

This compares the archives and sample calls in isolation. With no listener,
both clients report `error_game_js5connect` after four refusals. The screenshots,
class origins and loop traces go to `.ai/tmp/deob468/verify-{reference,rebuilt}/`.
Use a fresh label for each run. Keep private inputs, source, binaries and local
evidence out of Git.

See the [recovery notes](recovery/README.md) for the bytecode evidence,
reference hashes, replay checks and scope of verification.

## Check the first JS5 write

After the build, run the separate loopback comparison with the same isolation
prerequisites and Python 3.10+ available under `/usr`.

```bash
python3 recovery/loopback.py --label handshake
```

Each recorder accepts one connection, reads `0f 00 00 01 d4` and closes
without replying. The [startup trace](recovery/semantic/startup-js5.md)
shows how to resolve the aliases and follow the handshake through the bytecode.
