import io
import unittest

from recovery.semantic.resolve import MAP, NAMES, resolve


MAP_HEADER = "kind\toriginal_owner\toriginal_name\toriginal_desc\towner\tname\tdesc\n"
NAMES_HEADER = "kind\toriginal_owner\toriginal_name\toriginal_desc\tsemantic_name\tevidence\tconfidence\n"
SETUP = "method\tclient\ta\t(B)V\t"
TICK = "method\tclient\ta\t(I)V\t"
MAPPING = SETUP + "client\tmethod154\t(B)V\n" + TICK + "client\tmethod145\t(I)V\n"
FIRST = SETUP + "setup\tlf.run @211\thigh\n"
SECOND = TICK + "tick\tlf.c @107\thigh\n"


def lookup(names, mapping=MAPPING):
    return resolve(io.StringIO(MAP_HEADER + mapping), io.StringIO(NAMES_HEADER + names))


class NameTests(unittest.TestCase):
    def test_overloads(self):
        index = lookup(FIRST + SECOND)
        self.assertEqual(index["setup"][2], "client.method154(B)V")
        self.assertEqual(index["tick"][2], "client.method145(I)V")

    def test_missing_symbol(self):
        with self.assertRaisesRegex(ValueError, "Missing map symbol"):
            lookup(FIRST.replace("(B)V", "(B)I"))

    def test_ambiguous_map(self):
        with self.assertRaisesRegex(ValueError, "Ambiguous map symbol"):
            lookup(FIRST, MAPPING + SETUP + "client\tother\t(B)V\n")

    def test_missing_generated_name(self):
        with self.assertRaisesRegex(ValueError, "Invalid method symbol"):
            lookup(FIRST, MAPPING.replace("method154", ""))

    def test_duplicate_key(self):
        with self.assertRaisesRegex(ValueError, "Duplicate key"):
            lookup(FIRST + FIRST.replace("setup", "other"))

    def test_conflicting_alias(self):
        with self.assertRaisesRegex(ValueError, "Conflicting alias"):
            lookup(FIRST + SECOND.replace("tick", "setup"))

    def test_missing_evidence(self):
        with self.assertRaisesRegex(ValueError, "Missing evidence"):
            lookup(FIRST.replace("lf.run @211", "  "))

    def test_build_map(self):
        with MAP.open(encoding="utf-8") as mapping, NAMES.open(encoding="utf-8") as names:
            index = resolve(mapping, names)
        self.assertEqual(index["RecordStore"][:3], ("class", "tb", "class134"))
        self.assertEqual(index["readRecord"][2], "class134.method1026(II)[B")
        self.assertEqual(index["submitSocket"][2], "class25.method181(Ljava/lang/String;II)Lclass18;")
        self.assertEqual(index["submitThread"][2], "class25.method175(ILjava/lang/Runnable;I)Lclass18;")
