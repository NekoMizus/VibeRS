# Revision 468 local updates

The service supplies cache records to the two standalone clients. The test
opens **Existing User**, checks the empty form and clicks **Cancel**. Stop
there. Never enter credentials. There is no account or world server.

## Setup

Follow the [JDK 21 rebuild](../README.md#rebuild) and
[Linux isolation setup](../recovery/README.md#isolated-comparison).
Use Python 3.10+ under `/usr`. The automated test also needs the XTEST
extension in Xvfb for Java AWT Robot. Run commands at the project root.
The supplied workspace can select its cached JDK, Gradle distribution and
Xvfb with `source .ai/deob468/local/env.sh`.

Keep the original client and a single `cache-*.zip` for
[cache 633](https://archive.openrs2.org/caches/runescape/633) in
`.ai/original/`. The archive must match the Phase 1 SHA-256
`8728061dea27c0b6f5bfed1be76f29c2c7197b42c1c94994f4acbf30da6c506e`.
Leave it zipped. The service needs no map keys, network downloads or
third-party libraries.

### Automated comparison

Use a fresh label each time. This one command runs both short probes,
prepares the store and runs each JAR twice. Allow about three minutes.

```bash
python3 js5/login.py --label comparison
```

To stop after the status reply and first request, use
`python3 js5/login.py --probe --label reply`. That check needs no cache.
To prepare only the service input, run `python3 js5/cache.py`. It regenerates
the bytes offline and compares an existing `.ai/deob468/local/js5-468.bin`
before reuse. If they differ, inspect the file and move it aside to rebuild.

### Visible window

Use a trusted local X11 display such as `:0` and install `xauth`. This mode
shares the selected X11 socket and its display authorization with the
sandbox. It uses a new home, has only loopback networking and performs no
automated input or screen capture.

```bash
python3 js5/login.py --visible rebuilt --label window-rebuilt
```

Substitute `reference` and a fresh label to run the original JAR. Close the
window to finish. The launcher stops the session after five minutes.

## Observed exchange

[login.py](login.py) starts a fresh unprivileged Bubblewrap namespace for
each launch. [session.py](session.py) checks for only loopback and an empty
route table, then waits for the display and the listening service before
starting `client 1 local live lowmem free english game0` with `-Xverify:all`.
The selected JAR and service input are mounted read-only. Neither the
recovered sources nor the client classpath changed.

Both clients confirmed the [startup trace](../recovery/semantic/startup-js5.md)
in the short probe on `127.0.0.1:40001`.

| Sender | Hex bytes | Meaning |
| --- | --- | --- |
| Client | `0f 00 00 01 d4` | JS5 selector and revision 468 |
| Service | `00` | One success byte after validation |
| Client | `03 00 00 00` | Startup control |
| Client | `01 ff 00 ff` | Priority master request |

The probe reads exactly five then eight client bytes, reports the first
mismatch within either read and closes without sending a table. On fresh
full connections both clients accepted an uncompressed 16-entry master.
The cold clients then requested indexes 0–15 and ordinary groups. All four
runs sent a second code 3 control. Code 2 was tested synthetically only.

[cache.py](cache.py) follows six-byte index entries into 520-byte sectors.
It checks bounds, record and archive IDs, chunk numbers and termination.
It decompresses only archive indexes, interpreting format 5 as version zero
and reading the four-byte version in format 6. The private file starts with
ASCII `JS5` followed by format byte `01`. For each archive in order
it stores the version and group count, the original index record, then each
group ID, expected low 16 version bits and original group record. Each
record contains a size, CRC32 and raw bytes. All numbers are big-endian.

[Cache.java](src/main/java/js5/Cache.java) validates all containers before
binding. It checks the group CRC over the declared container, verifies a
version trailer only when exactly two extra bytes exist and keeps compressed
bodies opaque. It builds the master from each full index CRC and version.
The integration test checks both independent predictions against the bytes
written by the service.

| Bytes | SHA-256 |
| --- | --- |
| 128-byte table | `1ac028460d2b64f68a4ff5ac8cc55389e75b9eed535ab05ce68c827018b0037c` |
| `ff 00 ff 00 00 00 00 80` and table, excluding status | `dcdcbed9b8a735d0bd11d1602e3ff97159ff176f58ce9560e0842e230e04aa48` |

[Server.java](src/main/java/js5/Server.java) handles one connection at a
time. It accepts up to 64 queued requests and checks for priority work
between complete responses. [Response.java](src/main/java/js5/Response.java)
prefixes each original container with the three-byte key. The eight-byte
header leaves 504 body bytes in the first block. Each continuation uses
`ff` and up to 511 bytes. For compressed records the body includes four bytes
beyond the declared length. An invalid request closes that connection.
Read timeouts are three seconds for startup and 30 seconds for requests.
A 240-second connection deadline also bounds blocked writes.

## Cold and warm results

Both clients showed loading progress, opened the empty credentials form
and returned to the welcome screen. The following clean-build runs had
no client or JS5 errors, retries, unanswered requests or unsolicited
responses. Xvfb warned about the unprivileged owner of its private socket
directory. All display checks passed.

| Client | Cache | Priority | Normal | Indexes | Groups | Response bytes | Welcome (s) | Elapsed (s) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Original | Cold | 933 | 38,007 | 16 | 38,923 | 26,219,342 | 1.062 | 78.982 |
| Original | Warm | 1 | 0 | 0 | 0 | 136 | 0.653 | 4.121 |
| Rebuilt | Cold | 933 | 38,007 | 16 | 38,923 | 26,219,342 | 1.066 | 79.226 |
| Rebuilt | Warm | 1 | 0 | 0 | 0 | 136 | 0.639 | 4.170 |

Priority and response bytes include the master. Add one status byte per
connection. Elapsed time runs from JVM launch through the post-download
interaction and includes the quiet period. The two clients requested the
same keys at the same priorities. The order varied as priority requests
arrived during background downloads, so sector placement differed.

Each cold run started empty. The warm JVM inherited only its own JAR's
home. The cache is in `$HOME/.jagex_cache_32/runescape/` with
`HOME=/tmp/home` inside the namespace. Every cold download persisted
correctly. After both launches the test read the client's own sector chains
and compared 16 indexes and 38,923 group records byte for byte with the
supplied ZIP, including the trailers the client wrote.

The master is requested once per JVM. Both warm runs needed zero repeat
index or group transfers. Of 39,782 groups, the clients skipped 522 of 523
in archive 6 and 337 of 376 in archive 14. Those archives disable
[background fetching](../recovery/semantic/startup-js5.md#local-checks-and-download-triggers).
The other 14 archives downloaded completely.

[Screen.java](Screen.java) runs in a separate JVM on the private 765 × 503
client display area. It saves loading and welcome frames, then waits for
three seconds of unchanged traffic and cache modification times. After the
wait it verifies the welcome panel again, clicks **Existing User** at
(462, 291), verifies the empty form, clicks **Cancel** at (462, 321) and
checks for the original panel. The checks use reference pixel hashes over
the dialog, excluding the side animation and caret. The button coordinates
come from `da.a(BLlf;)V` at offsets 242–392 and 530–783. No keystrokes or
login requests were sent.

## Checks and troubleshooting

The clean offline build includes the synthetic [sector tests](test_cache.py)
and [protocol checks](src/checks/java/js5/ProtocolChecks.java). They cover
index formats and compression, damaged chains, trailer and CRC errors,
the 504, 505, 1,015 and 1,016 byte boundaries, split and pipelined input,
priority, invalid handshakes, missing groups and reconnects.
Run just these checks with `./gradlew :js5:check --offline`.

For the complete replay with cached development tools, keep the service
stopped during the independent recovery controls. The last command starts
and stops its own listeners.

```bash
./gradlew clean build --offline --no-build-cache --rerun-tasks --console=plain
sha256sum build/libs/client-468.jar build/reports/map.tsv
python3 recovery/verify.py --label refusal
python3 -B -m unittest discover -s recovery/semantic -v
python3 recovery/loopback.py --label first-write
python3 js5/login.py --label login
```

The probes retain a 25-second outer deadline. Each full run allows 180
seconds for transfer and disk activity, with a 220-second outer limit.
Keep all evidence private under `.ai/tmp/deob468/<label>/`. Each
`cold-*` or `warm-*` directory contains `network.txt`, `service.log`,
`client.log`, `screen.log`, PNGs and the successful run's `summary.json`.
Compare the last `request` and `sent` records by priority, archive and group.
A priority request can overtake a normal one. The test compares all
requests against completed responses, checks the actual master bytes and
rejects retries or client errors. A bad sector or container is reported
with its archive, group and reason. On a UI timeout check `timeout.png`
and the last loading stage.

These tests establish local startup and form interaction. Historical server
policy, post-login traffic, account authentication and world behavior remain
unverified.
