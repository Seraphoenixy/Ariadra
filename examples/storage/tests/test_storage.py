import unittest
import zlib

from storage import decode, encode


class StorageTests(unittest.TestCase):
    # REQ-001
    def test_default(self):
        """省略阈值时，压缩从 1024 字节开始。"""
        self.assertEqual(encode(b"x" * 1023), (False, b"x" * 1023))
        self.assertEqual(encode(b"x" * 1024), (True, zlib.compress(b"x" * 1024)))

    # REQ-002、REQ-003、REQ-004
    def test_limits(self):
        """在两个合法端点核对阈值前后及等号边界。"""
        for limit in (1, 65536):
            for size in (limit - 1, limit, limit + 1):
                with self.subTest(limit=limit, size=size):
                    payload = b"x" * size
                    record = encode(payload, limit)
                    expected = (True, zlib.compress(payload)) if size >= limit else (False, payload)
                    self.assertEqual(record, expected)
                    self.assertEqual(decode(record), payload)

    # REQ-004
    def test_invalid(self):
        """越界值、布尔值和非整数均触发异常。"""
        for value in (False, True, -1, 0, 65537, "2", 2.0, None):
            with self.subTest(value=value), self.assertRaises(ValueError):
                encode(b"x", value)

    # REQ-005
    def test_read_old(self):
        """调整阈值后仍能读取先前的两种记录。"""
        compressed = encode(b"abc", 3)
        plain = encode(b"abc", 4)
        self.assertTrue(compressed[0])
        self.assertFalse(plain[0])
        self.assertTrue(encode(b"abc", 1)[0])
        self.assertEqual(decode(compressed), b"abc")
        self.assertEqual(decode(plain), b"abc")
