package js5;

import java.io.BufferedInputStream;
import java.io.DataInputStream;
import java.io.EOFException;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.InetSocketAddress;
import java.net.ServerSocket;
import java.net.Socket;
import java.nio.file.Path;
import java.util.ArrayDeque;
import java.util.Arrays;
import java.util.HexFormat;
import java.util.concurrent.ScheduledThreadPoolExecutor;
import java.util.concurrent.TimeUnit;

/** One local 468 update connection at a time. */
public final class Server {
    private static final HexFormat HEX = HexFormat.ofDelimiter(" ");
    private static final byte[] HANDSHAKE = {15, 0, 0, 1, (byte) 0xd4};
    private static final int QUEUE_LIMIT = 64;

    private record Request(int priority, int archive, int group) {}

    private static void expect(InputStream input, String name, byte[] expected) throws IOException {
        byte[] actual = input.readNBytes(expected.length);
        System.out.println(name + " " + HEX.formatHex(actual));
        int offset = Arrays.mismatch(expected, actual);
        if (offset >= 0) {
            String got = offset == actual.length ? "EOF" : HEX.toHexDigits(actual[offset]);
            throw new IOException(name + " offset " + offset + ": expected "
                    + HEX.toHexDigits(expected[offset]) + ", got " + got);
        }
    }

    static void handshake(InputStream input, OutputStream output) throws IOException {
        expect(input, "handshake", HANDSHAKE);
        output.write(0);
        output.flush();
        System.out.println("status 00");
    }

    static void serve(DataInputStream input, OutputStream output, Cache cache) throws IOException {
        var urgent = new ArrayDeque<Request>();
        var normal = new ArrayDeque<Request>();
        while (true) {
            // Block for the first message only. A split next message must not hold
            // up ready responses. Reconsider priority at every response boundary.
            for (int i = urgent.size() + normal.size(); i < QUEUE_LIMIT; i++) {
                if (i > 0 && input.available() < 4) {
                    break;
                }
                int code = input.read();
                if (code < 0) {
                    return;
                }
                int archive;
                int group;
                try {
                    archive = input.readUnsignedByte();
                    group = input.readUnsignedShort();
                } catch (EOFException error) {
                    throw new IOException("truncated message, opcode " + code, error);
                }
                if (code == 0 || code == 1) {
                    System.out.println("request " + code + " " + archive + " " + group);
                    (code == 1 ? urgent : normal).add(new Request(code, archive, group));
                } else if ((code == 2 || code == 3) && archive == 0 && group == 0) {
                    System.out.println("control " + code);
                } else {
                    throw new IOException("invalid control or opcode " + code);
                }
            }
            if (urgent.isEmpty() && normal.isEmpty()) {
                continue;
            }
            Request request = (urgent.isEmpty() ? normal : urgent).remove();
            int archive = request.archive();
            int group = request.group();
            byte[] wire = Response.encode(archive, group, cache.get(archive, group));
            output.write(wire);
            output.flush();
            if (archive == 255 && group == 255) {
                System.out.println("master " + HEX.formatHex(wire));
            }
            System.out.println("sent " + request.priority() + " " + archive + " " + group + " " + wire.length);
        }
    }

    private static void connect(Socket socket, Cache cache) throws IOException {
        socket.setTcpNoDelay(true);
        socket.setSoTimeout(3000);
        var input = new DataInputStream(new BufferedInputStream(socket.getInputStream()));
        var output = socket.getOutputStream();
        handshake(input, output);
        if (cache == null) {
            expect(input, "after-status", new byte[]{3, 0, 0, 0, 1, -1, 0, -1});
            return;
        }
        socket.setSoTimeout(30_000);
        serve(input, output, cache);
    }

    private static void expire(Socket socket) {
        try {
            socket.close();
        } catch (IOException error) {
            System.err.println("close failed " + error.getMessage());
        }
    }

    static void accept(ServerSocket listener, Cache cache, ScheduledThreadPoolExecutor timer)
            throws IOException {
        try (Socket socket = listener.accept()) {
            // SO_TIMEOUT covers reads only. Bound the whole session, including a
            // peer that stops draining the send buffer. No work survives a disconnect.
            var deadline = timer.schedule(() -> expire(socket), 240, TimeUnit.SECONDS);
            try {
                connect(socket, cache);
            } catch (IOException error) {
                if (cache == null) {
                    throw error;
                }
                System.err.println("rejected " + error.getMessage());
            } finally {
                deadline.cancel(false);
            }
        }
    }

    public static void main(String[] args) throws IOException {
        if (args.length != 1) {
            throw new IllegalArgumentException("Usage: java -jar js5.jar --probe|STORE");
        }
        boolean probe = args[0].equals("--probe");
        Cache cache = probe ? null : Cache.load(Path.of(args[0]));
        try (var listener = new ServerSocket(); var timer = new ScheduledThreadPoolExecutor(1)) {
            listener.bind(new InetSocketAddress("127.0.0.1", 40001), 1);
            if (probe) {
                listener.setSoTimeout(12_000);
            }
            timer.setRemoveOnCancelPolicy(true);
            System.out.println("ready 127.0.0.1:40001");
            do {
                accept(listener, cache, timer);
            } while (!probe);
        }
    }
}
