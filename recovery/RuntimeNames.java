// Build tool only. Restore the original lookup namespace, including inherited references,
// without changing string constants or putting the gamepack on the compiler class path.
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.*;

import org.objectweb.asm.*;
import org.objectweb.asm.commons.ClassRemapper;
import org.objectweb.asm.commons.Remapper;
import org.objectweb.asm.tree.*;

final class RuntimeNames extends Remapper implements Opcodes {
    // These owners have no <init> in the verified 468 declaration table.
    private static final Set<String> NO_CONSTRUCTOR = Set.of(
        "a", "ad", "af", "cd", "ce", "df", "hc", "i", "id", "jb", "ke", "lc", "ma",
        "mb", "mc", "mf", "pa", "qa", "qb", "ra", "rd", "rf", "s", "sd", "tc");

    private final Map<String, String> classes = new HashMap<>();
    private final Map<String, String> members = new HashMap<>();
    private final List<String> rows = new ArrayList<>();

    @Override public String map(String name) {
        return classes.getOrDefault(name, name);
    }

    @Override public String mapFieldName(String owner, String name, String desc) {
        return classes.containsKey(owner) ? members.getOrDefault(name, name) : name;
    }

    @Override public String mapMethodName(String owner, String name, String desc) {
        return mapFieldName(owner, name, desc);
    }

    private static String takeOrigin(List<AnnotationNode> annotations) {
        if (annotations == null) return null;
        var it = annotations.iterator();
        while (it.hasNext()) {
            AnnotationNode a = it.next();
            if (a.desc.equals("LObfuscatedName;")) {
                it.remove();
                return (String) a.values.get(1);
            }
        }
        return null;
    }

    private void record(String kind, String owner, String name, String desc, String annotation) {
        String originalOwner = map(owner);
        String signature = kind.equals("field") ? mapDesc(desc) : mapMethodDesc(desc);
        String originalName = name;
        if (annotation != null) {
            String suffix = kind.equals("method") ? signature : "";
            if (!annotation.startsWith(originalOwner + ".") || !annotation.endsWith(suffix))
                throw new IllegalStateException("Mismatched origin " + annotation);
            originalName = annotation.substring(originalOwner.length() + 1, annotation.length() - suffix.length());
        }
        // UniqueRenamer gives inherited/overridden references the same global identifier.
        String previous = members.putIfAbsent(name, originalName);
        if (previous != null && !previous.equals(originalName))
            throw new IllegalStateException("Ambiguous member " + name);
        rows.add(String.join("\t", kind, originalOwner, originalName, signature, owner, name, desc));
    }

    private static boolean implicitConstructor(ClassNode owner, MethodNode method) {
        if (!method.name.equals("<init>") || !method.desc.equals("()V") || method.access != 0) return false;
        List<AbstractInsnNode> code = new ArrayList<>();
        for (var i : method.instructions) if (i.getOpcode() >= 0) code.add(i);
        return code.size() == 3 && code.get(0) instanceof VarInsnNode load && load.getOpcode() == ALOAD
            && load.var == 0 && code.get(1) instanceof MethodInsnNode call && call.getOpcode() == INVOKESPECIAL
            && call.owner.equals(owner.superName) && call.name.equals("<init>") && call.desc.equals("()V")
            && code.get(2).getOpcode() == RETURN && method.tryCatchBlocks.isEmpty();
    }

    private void collect(ClassNode node) {
        String owner = map(node.name);
        rows.add(String.join("\t", "class", owner, "", "", node.name, "", ""));
        if (NO_CONSTRUCTOR.contains(owner) && !node.methods.removeIf(m -> implicitConstructor(node, m)))
            throw new IllegalStateException("Expected only an implicit constructor in " + owner);
        for (var f : node.fields) {
            String origin = takeOrigin(f.invisibleAnnotations);
            if ("ec.lb".equals(origin)) f.access |= ACC_SYNTHETIC;
            record("field", node.name, f.name, f.desc, origin);
        }
        for (var m : node.methods) {
            String origin = takeOrigin(m.invisibleAnnotations);
            if ("ec.a(Ljava/lang/String;)Ljava/lang/Class;".equals(origin)) m.access |= ACC_SYNTHETIC;
            record("method", node.name, m.name, m.desc, origin);
        }
    }

    private void restore(Path input, Path output, Path report) throws IOException {
        List<ClassNode> nodes = new ArrayList<>();
        try (var paths = Files.list(input)) {
            for (var path : paths.filter(p -> p.toString().endsWith(".class")).sorted().toList()) {
                if (path.getFileName().toString().equals("ObfuscatedName.class")) continue;
                var node = new ClassNode();
                new ClassReader(Files.readAllBytes(path)).accept(node, 0);
                String original = takeOrigin(node.invisibleAnnotations);
                if (original == null || !original.matches("[a-z]+") || classes.containsValue(original))
                    throw new IllegalStateException("Invalid class mapping for " + path);
                classes.put(node.name, original);
                nodes.add(node);
            }
        }
        nodes.forEach(this::collect);
        Collections.sort(rows);
        Files.createDirectories(report.getParent());
        Files.writeString(report, "kind\toriginal_owner\toriginal_name\toriginal_desc\towner\tname\tdesc\n"
            + String.join("\n", rows) + "\n");
        Files.createDirectories(output);
        for (var node : nodes) {
            var writer = new ClassWriter(0);
            node.accept(new ClassRemapper(writer, this));
            Files.write(output.resolve(map(node.name) + ".class"), writer.toByteArray());
        }
    }

    public static void main(String[] args) throws IOException {
        new RuntimeNames().restore(Path.of(args[0]), Path.of(args[1]), Path.of(args[2]));
    }
}
