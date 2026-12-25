package js5;

import java.io.BufferedInputStream;
import java.io.DataInputStream;
import java.io.EOFException;
import java.io.IOException;
import java.nio.ByteBuffer;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Arrays;
import java.util.HashMap;
import java.util.Map;
import java.util.zip.CRC32;

/** Verified containers from cache.py. No decoding or disk access on the request path. */
final class Cache {
    private final Map<Integer, byte[]> records = new HashMap<>();

    static Cache load(Path path) throws IOException {
        if (Files.size(path) > 64 * 1024 * 1024) {
            throw new IOException("Store too large");
        }
        try (var in = new DataInputStream(new BufferedInputStream(Files.newInputStream(path)))) {
            return new Cache(in);
        }
    }

    Cache(DataInputStream in) throws IOException {
        if (in.readInt() != 0x4a533501) { // JS5, format 1
            throw new IOException("Wrong prepared store format");
        }
        var master = ByteBuffer.allocate(5 + 16 * 8);
        master.put((byte) 0).putInt(16 * 8);
        for (int archive = 0; archive < 16; archive++) {
            int version = in.readInt();
            int count = in.readUnsignedShort();
            byte[] index = read(in, 255, archive, -1);
            master.putInt(crc(index, index.length)).putInt(version);
            for (int i = 0; i < count; i++) {
                int group = in.readUnsignedShort();
                read(in, archive, group, in.readUnsignedShort());
            }
        }
        if (in.read() != -1) {
            throw new IOException("Extra records in prepared store");
        }
        records.put(0xff00ff, master.array());
    }

    private byte[] read(DataInputStream in, int archive, int group, int version) throws IOException {
        try {
            int size = in.readInt();
            int check = in.readInt();
            if (size < 5 || size > (archive == 255 ? 500_000 : 1_000_000)) {
                throw new IOException("invalid record length " + size);
            }
            byte[] raw = new byte[size];
            in.readFully(raw);
            byte[] data = container(raw, check, version);
            if (records.put(archive << 16 | group, data) != null) {
                throw new IOException("duplicate record");
            }
            return data;
        } catch (IOException error) {
            String reason = error instanceof EOFException ? "truncated record" : error.getMessage();
            throw new IOException("archive " + archive + " group " + group + ": " + reason, error);
        }
    }

    private static int crc(byte[] data, int length) {
        CRC32 crc = new CRC32();
        crc.update(data, 0, length);
        return (int) crc.getValue();
    }

    static byte[] container(byte[] raw, int expectedCrc, int version) throws IOException {
        if (raw.length < 5 || raw[0] < 0 || raw[0] > 2) {
            throw new IOException("invalid container header");
        }
        int length = ByteBuffer.wrap(raw).getInt(1);
        if (length < 0 || length > raw.length) {
            throw new IOException("invalid declared length " + length);
        }
        int end = length + (raw[0] == 0 ? 5 : 9);
        // Only groups can have a trailer. Compressed length excludes the four
        // bytes after the prefix, which may themselves be opaque.
        if (version >= 0 && raw.length == end + 2) {
            int trailer = Short.toUnsignedInt(ByteBuffer.wrap(raw).getShort(end));
            if (trailer != version) {
                throw new IOException("version " + trailer + ", expected " + version);
            }
        } else if (raw.length != end) {
            throw new IOException("container length or trailer mismatch");
        }
        if (crc(raw, end) != expectedCrc) {
            throw new IOException("CRC mismatch");
        }
        return end == raw.length ? raw : Arrays.copyOf(raw, end);
    }

    byte[] get(int archive, int group) throws IOException {
        byte[] data = records.get(archive << 16 | group);
        if (data == null) {
            throw new IOException("archive " + archive + " group " + group + ": missing record");
        }
        return data;
    }
}
