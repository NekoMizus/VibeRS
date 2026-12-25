package js5;

import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;
import java.io.DataInputStream;
import java.io.DataOutputStream;
import java.io.IOException;
import java.net.InetAddress;
import java.net.ServerSocket;
import java.net.Socket;
import java.nio.ByteBuffer;
import java.util.Arrays;
import java.util.HexFormat;
import java.util.concurrent.Executors;
import java.util.concurrent.ScheduledThreadPoolExecutor;
import java.util.concurrent.TimeUnit;
import java.util.zip.CRC32;

/** Synthetic, dependency-free protocol tests. No game data or client JVM needed. */
public final class ProtocolChecks {
    private static final byte[] INDEX = hex("00000000020500");
    private static final byte[] GROUP = hex("0200000002f01234561122");

    private static byte[] hex(String text) {
        return HexFormat.of().parseHex(text);
    }

    private static void check(boolean ok, String message) {
        if (!ok) {
            throw new AssertionError(message);
        }
    }

    private interface Operation {
        void run() throws IOException;
    }

    private static void rejects(String reason, Operation operation) {
        try {
            operation.run();
            throw new AssertionError("Accepted invalid input: " + reason);
        } catch (IOException error) {
            check(error.getMessage().contains(reason), "Wrong failure: " + error);
        }
    }

    private static int crc(byte[] data) {
        var crc = new CRC32();
        crc.update(data);
        return (int) crc.getValue();
    }

    private static byte[] fixture() throws IOException {
        var bytes = new ByteArrayOutputStream();
        var out = new DataOutputStream(bytes);
        out.writeInt(0x4a533501);
        for (int i = 0; i < 16; i++) {
            out.writeInt(i);
            out.writeShort(i == 1 ? 1 : 0);
            out.writeInt(INDEX.length);
            out.writeInt(crc(INDEX));
            out.write(INDEX);
            if (i == 1) {
                out.writeShort(0xfedc);
                out.writeShort(0xabcd);
                out.writeInt(GROUP.length + 2);
                out.writeInt(crc(GROUP));
                out.write(GROUP);
                out.writeShort(0xabcd);
            }
        }
        return bytes.toByteArray();
    }

    private static DataInputStream input(byte[] data) {
        return new DataInputStream(new ByteArrayInputStream(data));
    }

    private static void containers(Cache cache) throws IOException {
        var master = ByteBuffer.wrap(cache.get(255, 255));
        check(master.get() == 0 && master.getInt() == 128, "master prefix");
        for (int i = 0; i < 16; i++) {
            check(master.getInt() == crc(INDEX) && master.getInt() == i, "master order");
        }
        check(!master.hasRemaining(), "oversized master");
        check(Arrays.equals(INDEX, cache.get(255, 3)), "index bytes");
        check(Arrays.equals(GROUP, cache.get(1, 0xfedc)), "group trailer");
        check(Arrays.equals(GROUP, Cache.container(GROUP, crc(GROUP), 42)), "no trailer");
        rejects("version", () -> Cache.container(hex("00000000000102"), 0, 3));
        rejects("trailer", () -> Cache.container(hex("000000000001"), 0, 1));
        rejects("trailer", () -> Cache.container(hex("00000000000102"), 0, -1));
        rejects("CRC", () -> Cache.container(GROUP, 0, 1));
        rejects("header", () -> Cache.container(hex("0300000000"), 0, 0));
        rejects("declared length", () -> Cache.container(hex("00ffffffff"), 0, 0));
        rejects("declared length", () -> Cache.container(hex("007fffffff"), 0, 0));
        rejects("container length", () -> Cache.container(hex("0200000000"), 0, 0));
        byte[] store = fixture();
        rejects("archive 255 group 15: truncated", () ->
                new Cache(input(Arrays.copyOf(store, store.length - 1))));
        store[store.length - 1] ^= 1;
        rejects("archive 255 group 15: CRC", () -> new Cache(input(store)));
    }

    private static void framing() {
        int[][] cases = {{504, 512}, {505, 514, 512}, {1015, 1024, 512}, {1016, 1026, 512, 1024}};
        for (int type : new int[]{0, 1, 2}) {
            for (int[] test : cases) {
                int length = test[0] - (type == 0 ? 0 : 4);
                byte[] container = new byte[5 + test[0]];
                ByteBuffer.wrap(container).put((byte) type).putInt(length);
                for (int i = 5; i < container.length; i++) {
                    container[i] = (byte) (i % 251);
                }
                byte[] wire = Response.encode(0xfe, 0xabcd, container);
                check(wire.length == test[1], "wire length");
                check(ByteBuffer.wrap(wire).getInt() == (0xfeabcd00 | type)
                        && ByteBuffer.wrap(wire).getInt(4) == length, "response header");
                int marker = 2;
                int body = 5;
                for (int offset = 8; offset < wire.length; offset++) {
                    if (marker < test.length && offset == test[marker]) {
                        check(wire[offset] == -1, "missing marker at " + offset);
                        marker++;
                    } else {
                        check(wire[offset] == container[body++], "wrong body at " + offset);
                    }
                }
                check(body == container.length && marker == test.length, "incomplete response");
            }
        }
    }

    private static void messages(Cache cache) throws IOException {
        var output = new ByteArrayOutputStream();
        rejects("offset 4", () -> Server.handshake(input(hex("0f000001d3")), output));
        rejects("offset 0", () -> Server.handshake(input(hex("0e000001d4")), output));
        rejects("offset 2", () -> Server.handshake(input(hex("0f00")), output));
        check(output.size() == 0, "replied before validating handshake");
        // Force a read boundary at every byte, regardless of TCP coalescing.
        var split = new DataInputStream(new ByteArrayInputStream(hex("0f000001d4030000000101fedc")) {
            @Override
            public int read(byte[] bytes, int offset, int length) {
                return super.read(bytes, offset, Math.min(length, 1));
            }

            @Override
            public int available() {
                return Math.min(super.available(), 1);
            }
        });
        Server.handshake(split, output);
        Server.serve(split, output, cache);
        check(Arrays.equals(output.toByteArray(), hex("0001fedc0200000002f01234561122")), "split input");
        output.reset();
        // One normal request before a priority request in the same read.
        var batch = input(hex("030000000001fedc0200000001ff0003"));
        Server.serve(batch, output, cache);
        check(Arrays.equals(output.toByteArray(),
                hex("ff00030000000002050001fedc0200000002f01234561122")), "pipeline order or bytes");
        rejects("truncated", () -> Server.serve(input(hex("01ff00")), output, cache));
        rejects("control", () -> Server.serve(input(hex("03000001")), output, cache));
        rejects("opcode", () -> Server.serve(input(hex("05000000")), output, cache));
        rejects("archive 1 group 2: missing", () ->
                Server.serve(input(hex("01010002")), output, cache));
    }

    private static byte[] exchange(ServerSocket listener, byte[] request) throws IOException {
        try (var socket = new Socket(listener.getInetAddress(), listener.getLocalPort())) {
            socket.setSoTimeout(3000);
            for (byte b : request) {
                socket.getOutputStream().write(b);
            }
            socket.shutdownOutput();
            return socket.getInputStream().readNBytes(256);
        }
    }

    private static void reconnect(Cache cache) throws Exception {
        try (var listener = new ServerSocket(0, 1, InetAddress.getByName("127.0.0.1"));
             var timer = new ScheduledThreadPoolExecutor(1);
             var worker = Executors.newSingleThreadExecutor()) {
            listener.setSoTimeout(3000);
            var server = worker.submit(() -> {
                for (int i = 0; i < 3; i++) {
                    Server.accept(listener, cache, timer);
                }
                return null;
            });
            check(exchange(listener, hex("0f000001d3")).length == 0, "wrong revision");
            check(Arrays.equals(exchange(listener, hex("0f000001d401010002")), hex("00")), "missing");
            check(Arrays.equals(exchange(listener, hex("0f000001d4030000000101fedc")),
                    hex("0001fedc0200000002f01234561122")), "reconnect");
            server.get(5, TimeUnit.SECONDS);
        }
    }

    public static void main(String[] args) throws Exception {
        Cache cache = new Cache(input(fixture()));
        containers(cache);
        framing();
        messages(cache);
        reconnect(cache);
        System.out.println("Passed JS5 cache, framing, message and reconnect checks");
    }
}
