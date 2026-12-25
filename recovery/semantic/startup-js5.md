# Revision 468 startup and the first JS5 request

**Observed.** With `client 1 local live lowmem free english game0` and an empty
home, both JARs sent **`0f 00 00 01 d4`** to **`127.0.0.1:40001`**. The
recorder read five bytes and closed without replying. The first write selects
JS5 and gives the revision. The master-index request comes later.

## Part 2 prediction and Part 3 result

The [local JS5 runs](../../js5/README.md#observed-exchange) confirmed the
following prediction for both clients, including the order of the control
message and master request. The original five-byte recorder still closes
without a reply.

**Derived from bytecode.** In a separate isolated test, accept one connection
per JAR, verify those five bytes, then send exactly **`00`** on that socket.
Keep it open to read eight more client bytes under a deadline. Expect
**`03 00 00 00 01 ff 00 ff`**. Compare the byte stream even if a read splits
a message or combines both. Close there. No cache contents are needed.

| Direction | Message | Offset | Bytes | Value in hex | Meaning |
| --- | --- | ---: | ---: | --- | --- |
| Client → recorder | Handshake | 0 | 1 | `0f` | Selector 15, observed |
| Client → recorder | Handshake | 1 | 4 | `00 00 01 d4` | Revision 468, observed |
| Server → client | Status | 0 | 1 | `00` | Success |
| Client → server | Control | 0 | 1 | `03` | Startup state flag is false |
| Client → server | Control | 1 | 3 | `00 00 00` | Argument zero |
| Client → server | Request | 0 | 1 | `01` | Priority |
| Client → server | Request | 1 | 1 | `ff` | Archive 255 |
| Client → server | Request | 2 | 2 | `00 ff` | Group 255 |

Offsets start at zero in each message. Multibyte fields are big-endian.

**Unresolved.** The client selects control codes 2 and 3 by state. Startup
used code 3. The historical server's interpretation remains unverified.

## Replay and evidence

Use the [JDK 21 setup](../../README.md#rebuild) and
[Phase 1 isolation prerequisites](../README.md#isolated-comparison). The
recorder also needs Python 3.10+ under `/usr` inside Bubblewrap. Run at the
repository root with cached tools, prepared sources and fresh labels.

```bash
./gradlew clean build --offline --no-build-cache --rerun-tasks --console=plain
sha256sum build/libs/client-468.jar build/reports/map.tsv
python3 recovery/verify.py --label part2-control
python3 -B -m unittest discover -s recovery/semantic -v
python3 recovery/semantic/resolve.py > .ai/tmp/deob468/names.txt
python3 recovery/loopback.py --label part2-loopback
```

[resolve.py](resolve.py) joins [names.tsv](names.tsv) to the regenerated map
by kind, original owner, name and full descriptor. Class rows have empty
name and descriptor. Each alias identifies one declaration. The local index
shows both signatures, confidence and evidence in startup order. It makes
no source or runtime changes.

**Observed.** The rebuilt JAR and map matched both [recorded SHA-256
digests](../README.md#packaging-and-reproducibility) and the saved Phase 1
files byte for byte. All 72 aliases resolved and 14 Python tests passed.
The independent refusal test matched 5,459 declarations across 160 classes,
130 loaded classes and 1,046 sample lines. Each client reached `lf.run` in
two stack samples, caught four refused connections in `dc.run` and printed
`error_game_js5connect`. The original logged the socket failure at 272
and handler at 289. Frame timing varied. The two clients produced identical
starting and connecting frames across runs, but the paired screen samples
caught different loading stages.

**Observed.** [loopback.py](../loopback.py) matched the table's five bytes
for each client both before and after the clean build. Each launch used its
own unprivileged Bubblewrap namespace with only loopback, no external route,
a fresh home, Xvfb and a read-only copy of one JAR. The
[recorder](record.py) waits for the display and calls `listen` before starting
Java. It allows 12 seconds to accept and three seconds total for partial
reads, within a 25-second outer deadline. It closes the listener on accept
and sends no application bytes. The comparison reports the first differing
or missing offset. Keep `request.bin`, logs and copied JARs private under
`.ai/tmp/deob468/<label>-{reference,rebuilt}/`. A failed isolation setup
stops the test.

## From the main thread to the first socket

**Derived from bytecode.** Method offsets are decimal instruction positions
in the original JAR. The trace uses the [ordinary execution
assumption](../README.md#recovery-decisions) about `client.kb`. Inspect the
original owners directly, for example with this command.

```bash
javap -p -s -c -classpath .ai/original/runescape-*.jar \
    client lf dc cc ve t ga hc sa wc jf b jd tc nd me ea se q te ie de tb vf
```

1. **Main thread.** `client.main([Ljava/lang/String;)V` at 25–109 sets
   `mc.o = 1` (world), `ka.Yc = 2` (local) and `hd.ib = 0` (third argument
   `live`). At 350–385 it sets `ve.n` to loopback and passes 16, 1, 468,
   `runescape`, 765, 503 and 32 to `lf.a(IIILjava/lang/String;III)V`.
   That method stores 468 in `qf.J` at 17–18, builds the frame at 26–111,
   creates the dispatcher `wa.x` and submits the client at 114–144.
2. **Dispatcher.** `dc.<init>` at 263–316 opens local storage and starts its
   daemon. `dc.a(ILjava/lang/Runnable;I)Lcc;` at 8–17 queues a type 2 thread
   task via `dc.a(IIILjava/lang/Object;I)Lcc;` at 14–101, which appends
   under a monitor and notifies the worker. `dc.run()V` at 0–66 waits or
   dequeues. At 87–129 it starts the supplied runnable on a new daemon
   and sets priority 1 for this task.
3. **Client thread.** `lf.run()V` at 184–219 sets up the canvas, invokes
   `client.a(B)V` at 211 and selects the clock. For nonzero `ka.Yc`,
   `client.a(B)V` at 12–30 and 99–125 sets `be.D = 50000 + world`,
   `dd.L = 40000 + world` and `fc.E = dd.L`. Mode zero uses primary 43594
   and alternate 443. The second argument selects the ports. The third affects
   the cache setup.
4. **Tick before draw.** `lf.run` at 226–300 runs `lf.c(B)V` once per
   elapsed tick, then `lf.f(I)V`. The former dispatches `client.a(I)V`
   with 1000 at 103–107. That calls `client.d(Z)V` at 12–14, drains disk
   results via `ie.f(I)V` at 22, then calls `ve.b(B)V` at 88 or 182 in
   game states 0 or 5. Drawing goes through `lf.f(I)V` at 185 to
   `client.g(I)V` at 135–151, which uses the state-0 loading text and bar.
5. **Demand for the connection.** Game state `tb.g` and loading stage
   `be.B` start at zero (`tb.<clinit>` 0–1, `be.<clinit>` 23–24).
   `ve.b(B)V` at 13–207 advances 0 → 20 → 30 over successive calls.
   At 208–436 it creates archives 0–15 and advances to 40. At 437–799 it
   waits for weighted progress to reach 100 before stage 45. Each
   `t.a(IBZZZ)Lga;` at 16–62 calls `ga.<init>(Ltb;Ltb;IZZZ)V`, which
   registers at 44–52. With no master in `ra.i`, `hc.a(ILga;I)V` at
   71–91 queues a priority request for (255, 255) with no padding and
   records the waiting archive in `me.t`.
6. **One pending request.** `sa.a(ZBBIILga;I)V` at 0–59 computes
   `(archive << 16) + group` and returns on a priority hit in `o.ib`
   or `qa.d`. At 153–179 and 217–233 it creates the first `pf`, queues
   it in `o.ib` and increments `we.t`. `wc.a(ZJLv;)V` at 85–88 stores
   key `0xff00ff` in `v.q`. The next tick finds work. `client.d(Z)V`
   at 8–44 skips state 1000 and otherwise calls `jf.a(I)Z`. At 52–94
   that pump returns true if all four pending and in-flight counts are
   zero. With pending work and no `ac.kb` it returns false, so `client.d`
   calls `client.h(I)V` at 44.

## Connection and retry decisions

**Derived from bytecode.** `te.f` is the connection stage, independent of
`tb.g` and `be.B`. The tests in `client.h(I)V` are consecutive, so a call
can advance several stages. `te.f`, failure count `gf.m` and delay `qa.r`
start at zero (their owners' static initializers at 13–14, 39–40 and 66–67).

| Stage | Offset in `client.h(I)V` | Operation |
| ---: | --- | --- |
| 0 | 104–131 | Submit `ve.n` and `fc.E` to `dc.a(Ljava/lang/String;II)Lcc;`, save `hd.fb` and advance. |
| 1 | 134–178 | Poll volatile `cc.d`. Zero waits, 2 reports −1, 1 advances. |
| 2 | 181–262 | Wrap `cc.a` as `jc.X`, queue five bytes and save the time in `jd.mb`. |
| 3 | 265–349 | Read one status byte. Zero advances. Every nonzero result, including EOF (−1), goes to the error handler. |
| 4 | 352–401 | Hand the socket and `tb.g > 20` to `tc.a(Lb;IZ)V`. Clear stage, temporary socket, failure count and task. |

**Socket task.** The string overload at 10–19 requests type 1.
`cc.<init>` at 4–6 sets status zero. `dc.run` branches at 77–84, resolves
the host and constructs the socket at 253–272, then publishes the result
and status 1 at 275–280. Its failure handler writes status 2 at 289–292.

**Writer thread.** `client.h` at 210–246 allocates five bytes. It passes
literal 15 to `jd.b(BI)V` (store at 17) and literal **468** at 229 to
`jd.a(ZI)V`. This is a second constant, independent of `qf.J`. The int
stores at 34, 55, 76 and 94 use shifts 24, 16, 8 and 0 after masking JVM
int shift counts with 31. `b.a([BIIB)V` at 53–181 copies bytes 0–4 to
a ring buffer, submits the writer through the same type 2 task at 168
(priority 3) and wakes it. `b.run` waits at 34, writes at 118 and flushes
when drained at 144–163. The client thread can already be waiting for status.

**Status wait.** At startup (`tb.g <= 5`) the client goes directly to
`b.b(I)I` at 327, whose open-stream path calls `InputStream.read()` at 30.
`b.<init>` at 34–49 sets a 30,000 ms read timeout and TCP no-delay.
Above state 5, `b.c(B)I` at 27–34 checks availability first. If no byte
arrives for more than 30,000 ms, `client.h` at 290–320 reports −2.
An IOException caught inside `client.h`, including a blocking read timeout,
reports −3 at 402–412. A refused connection on the dispatcher instead
reaches stage 1 as task status 2.

**Failures.** `client.a(II)V` at 0–64 switches `fc.E` between primary and
alternate, increments `gf.m`, resets `te.f` and drops the temporary task
and socket. The count is cumulative until success. These branches use
the current error and the count **after** incrementing.

| Error and count | Original offsets | Result |
| --- | --- | --- |
| 7 or 9 on failure 2 or later | 67–86, 161–192 | `js5connect_full` at state ≤ 5, otherwise delay 3000 |
| 6 on failure 2 or later | 89–104, 146–160 | `js5connect_outofdate` |
| Other failures from count 4 | 107–145 | `js5connect` at state ≤ 5, otherwise delay 3000 |
| Below those thresholds | 107–114, 229 | Retry on the other port |

Fatal branches set `tb.g = 1000`. `lf.a(BLjava/lang/String;)V` at 18–50
prints the first error with prefix `error_game_`. Thus the refusal path
predicts 40001 → 50001 → 40001 → 50001. Only the first port was recorded.
The delay gate at `client.h` 88–103 decrements `qa.r` and skips work while
its previous value was positive. Separate guards at 8–87 handle four
CRC failures (`client.cb`, fatal `js5crc`) or four stream failures
(`ie.R`, fatal `js5io` at startup, otherwise delay 3000 and reduce to 3).

## After status zero

**Derived from bytecode.** `tc.a(Lb;IZ)V` at 5–67 installs `ac.kb`, calls
`nd.a(IZ)V` with zero and the state flag, then resets receive state.
At 70–174 it requeues outstanding requests. The optional write at 177–226
is skipped on a fresh start (`nb.<clinit>` 53–54 sets `nb.H = 0`).

- **Control first.** `nd.a(IZ)V` at 15–58 writes 3 when the flag is false
  and 2 when true, then a three-byte zero. `jd.h(II)V` at 24–83 writes
  the high, middle and low bytes in that order.
- **Request on the next pump.** `jf.a(I)Z` at 128–234 sends priority
  requests while fewer than 20 are in flight. It writes 1 followed by the
  three-byte key, moves the node from `o.ib` to `qa.d`, increments `jb.r`
  and decrements `we.t`. For the master the key is `ff 00 ff`. Normal
  requests use 0 at 242–354. These four-byte writes share the same writer.
- **Response framing.** `jf.a` at 365–565 accumulates a header across reads.
  At 574–687 it reads archive (offset 0, one byte), group (1, two bytes),
  compression (3, one byte) and length (4, four bytes), then looks up
  the in-flight key. An unknown key raises IOException. The readers are
  `jd.n(I)I` 20–40, `jd.m(I)I` 9–61 and `jd.c(Z)I` 20–103.
  At 688–759 the client reconstructs a five-byte container prefix from
  compression and length. Type zero takes `length` payload bytes. Other
  types take four additional bytes. Request padding is excluded from the
  wire count. The first 512-byte block includes the eight-byte header.
  Further blocks begin with `ff` and carry up to 511 payload bytes
  (767–896, 967–997, 1299–1316).
- **Master dispatch.** At 1000–1014 the complemented key comparison
  `~key == -16711936L` selects `0xff00ff`. At 1167–1245 the client saves
  the reconstructed buffer in `ra.i` and visits 256 possible slots, skipping
  nulls. For archive `i`, it reads two big-endian ints at container offset
  `5 + 8*i`, CRC then version, and calls `ga.c(version, crc, 16782)`.
  `hc.a(ILga;I)V` 23–70 also handles archives registered after receipt.
  The client reads these pairs directly. An uncompressed table for the
  16 registered archives needs 128 payload bytes. Its contents and any
  extra entries on the historical service remain unobserved. Both clients
  accepted the local 128-byte table.
- **Other responses.** At 1017–1159 the pump checks CRC32 over the
  reconstructed container excluding padding. A mismatch closes the socket,
  increments `client.cb` and returns false. A match clears the stream and
  CRC counters and calls `ga.a(ZIZZ[B)V`. At 1248–1291 the pump retires
  a completed request. Its IOException handler at 1331–1357 closes the
  socket, clears `ac.kb`, increments `ie.R` and returns false.

## Local checks and download triggers

**Derived from bytecode.** The master selects the expected archive metadata
before local validation begins. The local `idx255` store holds individual
archive indexes. A fresh client still requests the master.

1. **Archive index.** `ga.c(III)V` at 0–79 stores version in `hb` and CRC
   in `jb`. Without `ob` (store 255), the client requests (255, archive ID)
   with priority, expected CRC and zero padding. Otherwise `me.a(IILga;Ltb;)V`
   at 16–156 looks for a pending write with the same store and ID, then
   uses its bytes or reads `tb.a(0, id)`. Both paths pass the result to
   `ga.a(ZZ[BILtb;)V` with its second flag true.
2. **Index validation.** In that method, the store identity test at 19–25
   selects 255–455. A missing record triggers the priority request. For
   present data it computes CRC32 over the whole record, unpacks it and
   accepts format 5 (version zero) or 6 (next four bytes give the version).
   Other formats throw at 360–384. CRC or version mismatch requests the
   index again at 421–437. A match decodes the index and starts a scan at
   441–452. A downloaded index takes the path in `ga.a(ZIZZ[B)V` at 8–62,
   which queues a local write when possible, decodes and scans.
3. **Disk thread.** `ea.a([BI)V` at 362–466 fills group CRCs, versions
   and file counts. `ga.f(I)V` at 5–134 clears validity flags and, with
   a group store, queues reads for nonempty groups. `se.a(IZLtb;Lga;)V`
   at 8–72 adds a type 1 read. `q.c(B)V` at 14–43 starts `te` through
   the dispatcher if idle. `te.run` at 8–93 reads and queues completions.
   `ie.f(I)V` at 14–67 drains them back on the client thread and passes
   the second flag false. The last scheduled check marks the scan complete
   (`ga.a(ZZ[BILtb;)V` 28–47), even if a group needs replacement.
4. **Group validation.** `ga.a(ZZ[BILtb;)V` at 50–254 rejects missing
   records and lengths ≤ 2. It compares CRC32 over all but the last two
   bytes with `ea.A[id]` and the final unsigned big-endian version with
   `ea.h[id]`. Invalid groups clear `ga.Ab[id]`. They trigger a request
   for (archive ID, group ID) if `ga.nb` enables background fetching or
   the read is on demand. The latter sets priority. Archives 6 and 14
   disable background fetching (`ve.b` 290–297 and 394–401, `t.a(IBZZZ)Lga;`
   54–59, `ga.<init>` 33–36). `ga.a(II)V` at 8–66
   also requests an unvalidated group directly on demand. Group requests
   reserve two bytes. `ga.a(ZIZZ[B)V` at 71–149 fills them locally with
   the expected version and queues storage when available. `de.a(Ltb;I[BI)V`
   at 19–68 queues a type 0 write for `te.run` at 99–135.

### Record layout on disk

**Derived from bytecode.** `dc.a(ILjava/lang/String;II)V` at 337–475 opens
`main_file_cache.dat2`, numbered `idx` files and `idx255`.
`client.a(B)V` at 180–288 wraps the files and creates store 255 (500,000
byte limit). `t.a(IBZZZ)Lga;` at 16–59 builds each available group store
(1,000,000 byte limit). `tb.<init>` at 20–38 assigns index file `w`,
store ID `j`, limit `k` and shared data file `l`.

`tb.a(II)[B` locks the data file at 13–21. Both callers pass zero for
the index read's buffer offset and the record ID second. Multibyte fields
below are unsigned big-endian.

| File position | Fields relative to that position | Reader offsets |
| --- | --- | --- |
| Index at `6 * id` | Length at 0 (3 bytes), first sector at 3 (3 bytes) | 22–162 |
| Data at `520 * sector` | ID at 0 (2), zero-based chunk number at 2 (2), next sector at 4 (3), store ID at 7 (1) | 250–404 |
| Data at `520 * sector + 8` | Up to 512 bytes copied toward the declared length | 266–305, 484–544 |

The reader returns null on a short index, excessive length, bad sector
pointer, premature zero, wrong ID, chunk or store, or IOException
(22–58, 164–249, 406–483, 545–552). These eight-byte sector headers stay
on disk. The wire uses one response header and a continuation byte at each
later block boundary.

**Observed.** The independent [record samples](../Samples.java) passed
for a missing record and writes followed by reads of 1, 511, 512, 513,
1,537 and 12 bytes in both JARs. The first-write capture stops before
validation. The [cold and warm runs](../../js5/README.md#cold-and-warm-results)
check the records written during an actual update.
