"""BytesIO cases adapted from CPython Lib/test/test_memoryio.py."""
import io
import unittest


class BytesIOTest(unittest.TestCase):
    def test_seek(self):
        with io.BytesIO(b"1234567890") as stream:
            self.assertEqual(stream.seek(-3, 2), 7)
            self.assertEqual(stream.read(2), b"89")
            self.assertEqual(stream.seek(-1, 1), 8)
            self.assertEqual(stream.read(), b"90")
            self.assertRaises(ValueError, stream.seek, -1)
        self.assertRaises(ValueError, stream.read)

    def test_write(self):
        stream = io.BytesIO(b"hello")
        self.assertEqual(stream.write(b"H"), 1)
        self.assertEqual(stream.tell(), 1)
        stream.seek(6)
        stream.write(b"world")
        self.assertEqual(stream.getvalue(), b"Hello\x00world")
        self.assertRaises(TypeError, stream.write, None)
        stream.close()
        self.assertRaises(ValueError, stream.write, b"")


if __name__ == "__main__":
    unittest.main()
