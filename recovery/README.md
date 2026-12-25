# Revision 468 recovery record

The [build instructions](../README.md#rebuild) reproduce the reviewed Java tree
and the client JAR from one local input. Preparation and verification use fresh
directories under `.ai/tmp/deob468/`. Keep anything needed after a scratch reset
under `.ai/deob468/local/`. In the original workspace, `.ai/deob468/STATUS.md`
indexes the private evidence and gives the resume commands.

## Reference

The complete [client JAR](https://archive.openrs2.org/clients/31163) matched
the supplied catalog SHA-1 and contained 160 classes. The separate
[loader](https://archive.openrs2.org/clients/31850) never enters the build or
the launch classpath. In `client.main`, bytecode offset 350 selects loopback,
367 supplies build 468 and 372–385 supply the 765 × 503 dimensions and call
`lf.a`. This standalone entry takes seven arguments. The separate applet path
reads `worldid`, `modewhat`, `modewhere`, `lowmem`, `members`, `lang`, `game`, `js`
and `plug`.

The five original files retained their initial SHA-256 digests. Separately,
all 16 archive checksums, versions and group counts matched the
[cache 633 master index](https://archive.openrs2.org/caches/runescape/633).
All 39,782 groups matched the checksums and versions in their index tables.
The key list had 781 entries of the expected shape. All 28 PNG chunk CRCs
passed for the 2240 × 7936 map. Startup used an empty home with no supplied
cache, keys or map.

## Recovery decisions

Direct Vineflower output failed compilation on shadowed names and malformed
control flow. Naming alone still left 14 incomplete method bodies. CFR 0.152
provided a second reading of difficult methods. The original bytecode decided
each repair. To inspect any class, substitute its original owner from the map.

```bash
javap -p -s -c -v -classpath .ai/original/runescape-*.jar ja
```

The [profile](deob.toml) runs four Lost City passes. The broader predicate
pass was rejected because it deleted two fields.

1. `OpaquePredicatePort` simplified 1,729 tests and 297 assignments involving
   `client.kb`. The sole increment in `of.a(Z)V` at 1197–1207 depends on
   `lf.Q`. The only write to `lf.Q` in `sc.e(I)V` at 3884–3900 requires the
   nonzero value of `client.kb` saved at entry. Both start at zero. This
   inference assumes ordinary client execution without external field writes.
2. `MonitorPort` inlined 23 monitor exit subroutines, extended 32 exception
   ranges and normalized 32 local store/load pairs. This restored synchronized
   blocks including the record reader `tb.a(II)[B`. Both archives have 32
   monitor entries.
3. `AnnotateObfuscatedNames` records ownership and signatures.
4. `UniqueRenamer` supplies mechanical class, field and method identifiers.

[Preparation](prepare.py) runs Vineflower 1.12.0 with synthetic members kept,
checks the raw tree digest and writes repairs into a separate tree. It checks
the result before copying and refuses to overwrite local edits. A tree digest
hashes each sorted relative Java path, a zero byte and the binary file SHA-256.

| Bytecode evidence | Repair and check |
| --- | --- |
| `md.a(String)` at 6–17 attaches a cause and throws the same error. | Keep the `NoClassDefFoundError` in a local. Throwing the result of `initCause` gave javac the checked type `Throwable`. The missing-class test checks the cause. |
| `rc.b(II)I` at 91–102 uses `append(char)`. | Restore 130 commas and 107 closing parentheses in 107 exception builders. Check the diagnostic on a failed array copy. |
| Static writes occur in bytecode order, including `de.k` before `de.a`. | Move lifted expressions back into ordered blocks in 117 classes. Compare field and method references in all 132 static initializers. |
| `DUP2` retains the array and index for a read followed by a write. | Restore 53 compound assignments so each target is evaluated once. Both builds now have 169 such instructions. |
| `ja.<init>(I)V` at 41–44 adds and stores an int without narrowing. | A byte accumulator wrapped to zero and hung the first compiled client when `qd` requested capacity 500. The corrected loop reaches 256. The audit removed 39 extra byte and four extra short conversions. |
| `c.b(BII)V`, `n.d(II)I` and `n.e(II)I` convert directly to double. | Restore double literals to avoid losing precision through float intermediates. |

## Packaging and reproducibility

Gradle 8.14.5 uses JDK 21 with `--release 8`, UTF-8, annotation processing
disabled and empty client compile and runtime dependency sets. The JDK warns
about the Java 8 target and unchecked reflection in `class25`. The recovered
source set contains 160 client files and one annotation helper.

[RuntimeNames.java](RuntimeNames.java) uses ASM from the pinned development
tool to restore the runtime namespace after compilation. This preserves
literal and dynamic class lookups. It removes the helper and annotations,
drops 25 compiler-injected default constructors only after checking their
instruction shape and restores the synthetic flags on `ec.lb` and
`ec.a(String)`. The descriptor-aware map covers 160 classes, 3,660 fields
and 1,639 methods including initializers. Its digest must match the mapping
from the named intermediate.

The sole resource is the manifest. Gradle reproduces its bytes including the
historical `Created-By` value. There are no signature files, loader resources
or extra classpath entries. Class versions 45.3 and 48.0 become 52.0.
Recompilation also changes debug data, constant pool layout, some inherited
call owners and string concatenation. In `de.run`, javac repeats the finally
store at the exits where the original called a shared subroutine.

Two offline clean builds with task reruns and a separate clean project copy
produced identical JARs using Arch OpenJDK 21.0.13.1+2. The copy began without
generated sources, the wrapper JAR or the local recovery kit.

| Artifact | SHA-256 |
| --- | --- |
| Input JAR | `584fe24ecfe00981ce19445751d316f2a33d3bffa3bfe8a21cbf11b0fe45d12f` |
| Raw Java tree | `10cffc243f0c10f4d341a4f0e62790c9487b9906e7a0dfd5df0c83fdccd9cfed` |
| Repaired Java tree | `1baad5c409e2ee9e6ba90d2dc68f130840c9a1ad51c34fac52553d2393db786f` |
| Mapping TSV | `3e343f2c5cbda969d3af708eedb0d34302f36d990c8c820cb9c0e2df7d997739` |
| Client JAR | `bc5eddda0a1bc08702095e015d99e179bd362732f98ffc019e6d635c37e297b0` |

## Isolated comparison

The tested Linux setup uses Arch's merged `/usr` layout, unprivileged user and
network namespaces, Bubblewrap, Xvfb, `xdpyinfo`, fonts, ImageMagick 7 with
X11 and XWD support, Bash, coreutils and `cmp`. Use a full JDK 21 to retain
the applet APIs. With the wrapper distribution cached, repeat the checks from
the repository root.

```bash
./gradlew clean build --offline --no-build-cache --rerun-tasks --console=plain
sha256sum build/libs/client-468.jar build/reports/map.tsv
python3 recovery/verify.py --label repeat
```

Gradle checks the source count, mapping, dependencies and archive contents.
Its `test` task has no test sources. The separate verifier runs three checks.

- [Check.java](Check.java) reads both archives as data. All 5,459 declarations,
  resource bytes, constants, checked exception lists, initializer references
  and selected per-method instruction counts matched. It rejected the earlier
  hanging build with differences in 24 methods.
- [isolated.sh](isolated.sh) runs each copied JAR as an unprivileged user on
  its own display with a disposable home, cleared environment, loopback only
  and a 25-second deadline. Both launched with `-Xverify:all` and
  `client 1 local live lowmem free english game0`. The 130 startup classes
  came from the selected JAR. Both drew a byte-identical “Starting game
  engine...” frame and appeared twice in the `lf.run` loop. Four refused
  connections in `dc.run` led to `error_game_js5connect`. The later screen
  was black. The harness terminated the processes after the second trace.
- [Samples.java](Samples.java) runs separately in each sandbox. It loads and
  checks the origin of every client class, tests six table sizes, 1,024 numeric
  inputs, reflection, interning, exception paths and synthetic record reads and
  writes across sector boundaries. The 1,046 output lines matched exactly.

The first drawing is brief. The verifier reports inconclusive screen evidence
when snapshots differ or a frame is missed. It always requires two loop traces,
the reference update failure, matching class sets and matching sample results.
No endpoint, host, authentication, cryptography or integrity checks were changed.
These checks cover the observed paths and do not establish equivalence of
every method. The later [local update test](../js5/README.md) reaches the
login form. Authentication, gameplay, applet hosting and live services
remain untested.

The separate [startup and JS5 trace](semantic/startup-js5.md) follows the
first connection through the original bytecode. It includes the loopback
capture, the alias index and the expected exchange after a successful status.
