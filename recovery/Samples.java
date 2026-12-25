// Run in a separate, network-isolated JVM against a single client at a time.
import java.io.File;
import java.net.URL;
import java.util.Arrays;
import java.util.Random;
import java.util.jar.JarFile;

final class Samples {
    private static void check(boolean ok, String reason) {
        if (!ok) throw new AssertionError(reason);
    }

    private static void verifyClasses() throws Exception {
        File file = new File("client.jar").getCanonicalFile();
        URL origin = file.toURI().toURL();
        int count = 0;
        try (JarFile jar = new JarFile(file)) {
            var entries = jar.entries();
            while (entries.hasMoreElements()) {
                String name = entries.nextElement().getName();
                if (!name.endsWith(".class")) continue;
                Class<?> type = Class.forName(name.substring(0, name.length() - 6), false, Samples.class.getClassLoader());
                check(origin.equals(type.getProtectionDomain().getCodeSource().getLocation()), name);
                type.getDeclaredFields();
                type.getDeclaredMethods();
                type.getDeclaredConstructors();
                count++;
            }
        }
        check(count == 160, "Class coverage");
        System.out.println("Verified " + count + " client classes from the copied JAR");
    }

    private static void numbers() {
        int[] edges = {0, 1, -1, 2, 3, 255, 256, 257, Integer.MIN_VALUE, Integer.MAX_VALUE};
        Random random = new Random(468);
        for (int i = 0; i < 1024; i++) {
            int n = i < edges.length ? edges[i] : random.nextInt();
            int bits = rc.b(-125, n);
            int rounded = ga.f(n, -30310);
            int part = ha.b(n, 100);
            check(bits == Integer.bitCount(n), "Bit count");
            System.out.println(n + " " + bits + " " + rounded + " " + part);
        }
    }

    private static void capacities() throws Exception {
        // qd.<clinit> requests 500 entries. A byte-sized accumulator never terminates.
        var buckets = ja.class.getDeclaredField("J");
        var entries = wc.class.getDeclaredField("t");
        buckets.setAccessible(true);
        entries.setAccessible(true);
        for (int size : new int[]{1, 64, 128, 129, 260, 500}) {
            Object table = buckets.get(new ja(size));
            int length = ((Object[]) entries.get(table)).length;
            check(length == Integer.highestOneBit(Math.max(1, size - 1)), "Table capacity");
            System.out.println("Table " + size + " " + length);
        }
    }

    private static void strings() throws Exception {
        check(de.a != null && de.h != null && de.h == de.i, "Static initializer order");
        for (String name : new String[]{"pd", "bb", "ic", "md", "ca", "ec"}) {
            check(gb.a(name, -100) == Class.forName(name), "Reflection " + name);
        }
        try {
            md.a("missing.TestClass468");
            throw new AssertionError("Expected missing class");
        } catch (NoClassDefFoundError error) {
            check(error.getCause() instanceof ClassNotFoundException, "Lost exception cause");
            System.out.println(error.getCause());
        }
        for (String input : new String[]{"", "test", "A)2B", "abc(", "a\0b", "42"}) {
            ec value = kd.a(input, true);
            check(kd.a(input, true) == value, "Synchronized string interning");
            System.out.println(Arrays.toString(value.e(122)) + " " + value.hashCode());
        }
        try {
            kd.a("abc", true).a((byte)-126, 0, 0, 3, new byte[0]);
            throw new AssertionError("Expected invalid destination");
        } catch (wf error) {
            check(error.a.contains("ec.HA(-126,0,0,3,{...})"), error.a);
            System.out.println(error.a);
        }
    }

    private static vf storage(String name) throws Exception {
        return new vf(new lb(new File(System.getProperty("user.home"), name), "rw", 65536), 1024, 0);
    }

    private static void records() throws Exception {
        vf data = storage("test.dat2");
        vf index = storage("test.idx");
        try {
            tb store = new tb(2, data, index, 4096);
            check(store.a(0, 7) == null, "Missing record");
            for (int size : new int[]{1, 511, 512, 513, 1537, 12}) {
                byte[] payload = new byte[size];
                new Random(size).nextBytes(payload);
                check(store.a((byte)-80, 7, size, payload), "Write record");
                byte[] actual = store.a(0, 7);
                check(Arrays.equals(payload, actual), "Read record");
                System.out.println("Record " + size + " " + Arrays.hashCode(actual));
            }
        } finally {
            data.c(-16279);
            index.c(-16279);
        }
    }

    public static void main(String[] args) throws Exception {
        verifyClasses();
        Class.forName("client");
        capacities();
        numbers();
        strings();
        records();
        System.out.println("All sample checks passed");
    }
}
