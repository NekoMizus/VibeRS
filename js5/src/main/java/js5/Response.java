package js5;

import java.nio.ByteBuffer;

final class Response {
    /** Prepend the key to the validated five-byte prefix, then frame the entire body. */
    static byte[] encode(int archive, int group, byte[] container) {
        int body = container.length - 5;
        int markers = Math.ceilDiv(Math.max(body - 504, 0), 511);
        var wire = ByteBuffer.allocate(8 + body + markers);
        wire.put((byte) archive).putShort((short) group).put(container, 0, 5);
        int first = Math.min(body, 504);
        wire.put(container, 5, first);
        for (int offset = 5 + first; offset < container.length; offset += 511) {
            wire.put((byte) 0xff).put(container, offset, Math.min(511, container.length - offset));
        }
        return wire.array();
    }
}
