"""Public synthetic fixtures for the offline store reader."""
import bz2
import gzip
import struct
import unittest

from cache import metadata, record


class SectorTests(unittest.TestCase):
    def setUp(self):
        # Non-contiguous chain 2 -> 1 with a single byte in the last chunk.
        self.index = bytes(6) + bytes.fromhex("000201 000002")
        self.data = bytearray(1560)
        self.data[1040:1048] = bytes.fromhex("0001 0000 000001 03")
        self.data[1048:] = bytes(range(256)) * 2
        self.data[520:529] = bytes.fromhex("0001 0001 000000 03 78")

    def test_multisector(self):
        self.assertEqual(record(self.data, self.index, 3, 1), bytes(range(256)) * 2 + b"x")

    def test_short_final_sector(self):
        data = bytes(520) + bytes.fromhex("0001 0000 000000 03 78")
        self.assertEqual(record(data, bytes(6) + bytes.fromhex("000001 000001"), 3, 1), b"x")

    def test_missing_and_invalid_sizes(self):
        for index in (self.index[:-1], bytes(12), bytes(6) + bytes.fromhex("0f4241 000001")):
            with self.subTest(index=index), self.assertRaisesRegex(ValueError, "archive 3 group 1"):
                record(self.data, index, 3, 1)
        with self.assertRaisesRegex(ValueError, "invalid sector"):
            record(self.data[:-1], self.index, 3, 1)

    def test_chain_errors(self):
        for offset, value, error in [(1041, 0, "record"), (1043, 1, "chunk"),
                                     (1047, 2, "record"), (1046, 0, "sector"),
                                     (1046, 3, "sector"), (1046, 2, "chunk"),
                                     (526, 2, "continues")]:
            bad = self.data.copy()
            bad[offset] = value
            with self.subTest(offset=offset, value=value), self.assertRaisesRegex(ValueError, error):
                record(bad, self.index, 3, 1)


class MetadataTests(unittest.TestCase):
    def test_index_formats(self):
        for version, header in [(0, b"\x05"), (99, b"\x06\0\0\0\x63")]:
            for flags in (0, 1):
                data = (header + struct.pack(">BHHH", flags, 2, 0, 0xfedc) + bytes(8 * flags)
                        + struct.pack(">IIII", 7, 0x80000001, 11, 0xabcd))
                for kind, packed in enumerate((data, bz2.compress(data, 1)[4:], gzip.compress(data))):
                    with self.subTest(version=version, flags=flags, kind=kind):
                        prefix = struct.pack(">BI", kind, len(packed))
                        if kind:
                            prefix += struct.pack(">I", len(data))
                        self.assertEqual(metadata(prefix + packed),
                                         (version, [(0, 7, 11), (0xfedc, 0x80000001, 0xabcd)]))

    def test_bad_index(self):
        for reason, raw in [("format", "00 00000001 07"), ("length", "01 00000001"),
                            ("flags", "00 00000004 05 02 0000"),
                            ("group ID", "00 00000008 05 00 0002 0001 0000")]:
            with self.subTest(reason=reason), self.assertRaisesRegex(ValueError, reason):
                metadata(bytes.fromhex(raw))
