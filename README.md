# VibeRS

VibeRS recovers the revision 468 Java client from a private copy of the August
2007 gamepack. The current milestone ends at isolated startup. Both the original
and the rebuilt client draw the same loading bar and enter the game loop before
reporting `error_game_js5connect` with no update service available.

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

## Verify startup

On an unprivileged Linux account with the [isolation prerequisites](recovery/README.md#isolated-comparison),
run the following from the project root.

```bash
python3 recovery/verify.py --label verify
```

This compares the two archives, runs each in a separate offline environment
and compares the results of deterministic sample calls. The screenshots,
class origins and loop traces go to `.ai/tmp/deob468/verify-{reference,rebuilt}/`.
Use a fresh label for each run. Keep private inputs, source, binaries and local
evidence out of Git.

See the [recovery notes](recovery/README.md) for the bytecode evidence,
reference hashes, replay checks and scope of verification.
