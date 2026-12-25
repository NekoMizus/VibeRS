import unittest
from unittest.mock import Mock, call, patch

from recovery.semantic.record import check_request, read_request


class RecorderTests(unittest.TestCase):
    @patch("recovery.semantic.record.time.monotonic", side_effect=[10, 11, 12])
    def test_partial_reads_share_deadline_and_size_limit(self, clock):
        stream = Mock()
        stream.recv.side_effect = [b"\x0f", b"\x00\x00", b"\x01\xd4"]
        data = read_request(stream, 13)
        self.assertEqual(data, bytes.fromhex("0f 00 00 01 d4"))
        check_request(data)
        self.assertEqual(stream.recv.call_args_list, [call(5), call(4), call(2)])
        self.assertEqual(stream.settimeout.call_args_list, [call(3), call(2), call(1)])

    @patch("recovery.semantic.record.time.monotonic", return_value=10)
    def test_truncated_read(self, clock):
        stream = Mock()
        stream.recv.side_effect = [b"\x0f\x00", b""]
        with self.assertRaisesRegex(ValueError, "Truncated request at offset 2"):
            check_request(read_request(stream, 13))

    @patch("recovery.semantic.record.time.monotonic", side_effect=[10, 13])
    def test_deadline_expires_between_reads(self, clock):
        stream = Mock()
        stream.recv.return_value = b"\x0f"
        with self.assertRaisesRegex(TimeoutError, "offset 1"):
            read_request(stream, 13)
        stream.recv.assert_called_once_with(5)

    @patch("recovery.semantic.record.time.monotonic", return_value=10)
    def test_socket_timeout(self, clock):
        stream = Mock()
        stream.recv.side_effect = TimeoutError
        with self.assertRaisesRegex(TimeoutError, "offset 0"):
            read_request(stream, 13)

    def test_first_difference(self):
        with self.assertRaisesRegex(ValueError, "offset 3, expected 01, got 02"):
            check_request(bytes.fromhex("0f 00 00 02 d5"))

    def test_extra_trace_data(self):
        with self.assertRaisesRegex(ValueError, "Unexpected byte at offset 5"):
            check_request(bytes.fromhex("0f 00 00 01 d4 00"))
