"""Normalize the pinned 468 sector store offline, without decoding any group payloads."""
import bz2
from collections import defaultdict
import gzip
from hashlib import sha256
from io import BytesIO
import os
from pathlib import Path
import struct
from zipfile import ZipFile
from zlib import crc32

ROOT = Path(__file__).resolve().parents[1]
SOURCE_SHA256 = "8728061dea27c0b6f5bfed1be76f29c2c7197b42c1c94994f4acbf30da6c506e"
STORE = ROOT / ".ai/deob468/local/js5-468.bin"


def record(data, index, archive, group):
    """Read one idx entry and follow its dat2 chain, including a possible short final sector."""
    key = f"archive {archive} group {group}"
    offset = group * 6
    if offset + 6 > len(index):
        raise ValueError(f"{key}: missing index entry")
    size = int.from_bytes(index[offset:offset + 3], "big")
    sector = int.from_bytes(index[offset + 3:offset + 6], "big")
    if not 0 < size <= (500_000 if archive == 255 else 1_000_000):
        raise ValueError(f"{key}: missing or invalid length {size}")
    result = bytearray()
    for chunk in range((size + 511) // 512):
        pos = sector * 520
        end = pos + 8 + min(512, size - len(result))
        if not sector or end > len(data):
            raise ValueError(f"{key}: invalid sector {sector} at chunk {chunk}")
        if struct.unpack_from(">HH", data, pos) != (group, chunk) or data[pos + 7] != archive:
            raise ValueError(f"{key}: wrong record or chunk {chunk} at sector {sector}")
        result.extend(data[pos + 8:end])
        sector = int.from_bytes(data[pos + 4:pos + 7], "big")
    if sector:
        raise ValueError(f"{key}: chain continues past declared length")
    return result


def metadata(raw):
    """Decode only the index fields needed to check the original group containers."""
    compression, length = struct.unpack_from(">BI", raw)
    if len(raw) != length + (5 if compression == 0 else 9):
        raise ValueError("invalid index container length")
    if compression == 0:
        payload = raw[5:]
    elif compression in (1, 2):
        # The verified ZIP uses headerless BZip2 (100 kB blocks) and GZip.
        payload = (bz2.decompress(b"BZh1" + raw[9:]) if compression == 1
                   else gzip.decompress(raw[9:]))
        if len(payload) != int.from_bytes(raw[5:9], "big"):
            raise ValueError("wrong unpacked index size")
    else:
        raise ValueError(f"unknown compression {compression}")
    if not payload or payload[0] not in (5, 6):
        raise ValueError("unsupported index format")
    pos = 5 if payload[0] == 6 else 1
    version = int.from_bytes(payload[1:pos], "big")
    flags, count = struct.unpack_from(">BH", payload, pos)
    if flags not in (0, 1):
        raise ValueError("unsupported index flags")
    pos += 3
    group = 0
    ids = []
    for delta in struct.unpack_from(f">{count}H", payload, pos):
        group += delta
        if group > 65535 or (ids and not delta):
            raise ValueError("invalid group ID")
        ids.append(group)
    pos += (2 + 4 * flags) * count  # IDs, then optional name hashes
    crcs = struct.unpack_from(f">{count}I", payload, pos)
    versions = struct.unpack_from(f">{count}I", payload, pos + 4 * count)
    return version, list(zip(ids, crcs, versions))


def normalize(source):
    # Pin the entire input before decompressing. No ZIP paths are extracted.
    if sha256(source).hexdigest() != SOURCE_SHA256:
        raise ValueError("Expected the Phase 1 cache #633 ZIP")
    output = BytesIO()
    output.write(b"JS5\x01")
    total = 0
    with ZipFile(BytesIO(source)) as cache:
        data = cache.read("cache/main_file_cache.dat2")
        indexes = cache.read("cache/main_file_cache.idx255")
        for archive in range(16):
            raw = record(data, indexes, 255, archive)
            try:
                version, groups = metadata(raw)
            except (ValueError, struct.error, OSError, EOFError) as error:
                raise ValueError(f"archive 255 group {archive}: {error}") from error
            # Keep the original bytes. Cache.java checks every CRC and version
            # and resolves optional trailers before publishing the store.
            output.write(struct.pack(">IHII", version, len(groups), len(raw), crc32(raw)))
            output.write(raw)
            index = cache.read(f"cache/main_file_cache.idx{archive}")
            for group, check, revision in groups:
                raw = record(data, index, archive, group)
                output.write(struct.pack(">HHII", group, revision & 0xffff, len(raw), check))
                output.write(raw)
            total += len(groups)
    if total != 39_782:
        raise ValueError(f"Expected 39782 groups, decoded {total}")
    return output.getvalue()


def source_zip():
    files = list((ROOT / ".ai/original").glob("cache-*.zip"))
    if len(files) != 1 or files[0].is_symlink() or files[0].stat().st_size != 30_318_222:
        raise ValueError("Provide the single supplied cache-*.zip under .ai/original/")
    return files[0]


def check_disk(home, keys):
    """Compare the client's sector records, including its own version trailers."""
    folder = home / ".jagex_cache_32/runescape"
    disk = (folder / "main_file_cache.dat2").read_bytes()
    groups = defaultdict(list)
    for archive, group in keys:
        groups[archive].append(group)
    with ZipFile(source_zip()) as cache:
        source = cache.read("cache/main_file_cache.dat2")
        for archive, ids in groups.items():
            name = f"main_file_cache.idx{archive}"
            original = cache.read(f"cache/{name}")
            index = (folder / name).read_bytes()
            for group in ids:
                expected = record(source, original, archive, group)
                if record(disk, index, archive, group) != expected:
                    raise ValueError(f"archive {archive} group {group}: client's record differs")


def prepare():
    data = normalize(source_zip().read_bytes())
    STORE.parent.mkdir(parents=True, exist_ok=True)
    if STORE.exists():
        if STORE.is_symlink() or STORE.stat().st_size != len(data) or STORE.read_bytes() != data:
            raise ValueError(f"Prepared store differs, move it aside before replaying: {STORE}")
    else:
        with STORE.open("xb") as target:
            target.write(data)
    print(f"Prepared 16 indexes and 39782 groups in {STORE.relative_to(ROOT)}", flush=True)
    return STORE


if __name__ == "__main__":
    os.umask(0o077)
    prepare()
