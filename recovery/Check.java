// Structural regression checks. Both JARs are data, never entries on this tool's class path.
import java.io.IOException;
import java.util.*;
import java.util.zip.ZipFile;
import org.objectweb.asm.ClassReader;
import org.objectweb.asm.Opcodes;
import org.objectweb.asm.tree.*;

class Check implements Opcodes {
    record Declaration(int flags, Object detail) {}
    record MethodChecks(List<String> exceptions, Map<Integer, Integer> counts,
                        List<String> initialization, List<Integer> punctuation) {}

    static MethodChecks checks(MethodNode method) {
        Map<Integer, Integer> counts = new TreeMap<>();
        List<String> initialization = new ArrayList<>();
        List<Integer> punctuation = new ArrayList<>();
        for (var insn : method.instructions) {
            int op = insn.getOpcode();
            if ((op >= I2L && op <= I2S) || (op >= ISHL && op <= LUSHR)
                    || op == MONITORENTER || op == DUP2 || op == IDIV || op == IREM)
                counts.merge(op, 1, Integer::sum);
            if (method.name.equals("<clinit>")) {
                if (insn instanceof FieldInsnNode f)
                    initialization.add(op + " " + f.owner + "." + f.name + f.desc);
                if (insn instanceof MethodInsnNode m)
                    initialization.add(op + " " + m.owner + "." + m.name + m.desc);
            }
            if (insn instanceof MethodInsnNode m && m.name.equals("append") && m.desc.startsWith("(C)")
                    && insn.getPrevious() instanceof IntInsnNode c)
                punctuation.add(c.operand);
            // javac folds "name(" + ')' for no-argument diagnostics.
            if (insn instanceof LdcInsnNode c && c.cst instanceof String s && s.endsWith("()"))
                punctuation.add((int) ')');
        }
        return new MethodChecks(method.exceptions, counts, initialization, punctuation);
    }

    static Map<String, Declaration> read(String file) throws IOException {
        var result = new TreeMap<String, Declaration>();
        try (var zip = new ZipFile(file)) {
            var entries = zip.entries();
            while (entries.hasMoreElements()) {
                var entry = entries.nextElement();
                if (entry.isDirectory()) continue;
                String path = entry.getName();
                byte[] bytes;
                try (var stream = zip.getInputStream(entry)) {
                    bytes = stream.readAllBytes();
                }
                if (!path.endsWith(".class")) {
                    result.put(path, new Declaration(0, Base64.getEncoder().encodeToString(bytes)));
                    continue;
                }
                var c = new ClassNode();
                new ClassReader(bytes).accept(c, ClassReader.SKIP_DEBUG | ClassReader.SKIP_FRAMES);
                if (!path.equals(c.name + ".class")) throw new IOException("Incorrect path " + path);
                result.put(path, new Declaration(c.access, c.superName + c.interfaces.toString()));
                for (var f : c.fields)
                    result.put(c.name + "." + f.name + ":" + f.desc, new Declaration(f.access, f.value));
                for (var m : c.methods)
                    result.put(c.name + "." + m.name + m.desc, new Declaration(m.access, checks(m)));
            }
        }
        return result;
    }

    public static void main(String[] args) throws IOException {
        var original = read(args[0]);
        var rebuilt = read(args[1]);
        var names = new TreeSet<>(original.keySet());
        names.addAll(rebuilt.keySet());
        names.removeIf(key -> Objects.equals(original.get(key), rebuilt.get(key)));
        if (original.size() != 5460 || !names.isEmpty())
            throw new IllegalStateException("Review " + names.size() + " differences " + names.stream().limit(20).toList());
        System.out.println("Matched 5,459 declarations, resource bytes, initializer references and selected instructions");
    }
}
