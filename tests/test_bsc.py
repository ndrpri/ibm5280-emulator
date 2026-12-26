import unittest
import bsc


class TransparentTests(unittest.TestCase):
    def test_ibm_patterns(self):
        for number, size in [(21,120), (22,144)]:
            data = bsc.test_data(number)
            self.assertEqual(len(data), size)
            self.assertEqual(data[:3], bytes.fromhex('c1c2c3'))
            self.assertEqual(data[26:36], bytes(range(240,250)))
            self.assertEqual(data[36:], bytes(range(size-36)))
            block = bsc.encode(data)
            self.assertEqual(len(block), size+7)
            self.assertEqual(bsc.decode(block), data)

    def test_known_crc16_arc(self):
        self.assertEqual(bsc.crc16(b'123456789'), bytes.fromhex('3dbb'))

    def test_binary(self):
        payload = bytes(range(256)) + b'\x10\x10\x03\x10'
        self.assertEqual(bsc.decode(bsc.encode(payload)), payload)

    def test_corruption(self):
        block = bsc.encode(b'\x10ABC')
        for bad in (block[:-1], block[1:], block[:2]+block[3:],
                    block.replace(b'ABC', b'ABD')):
            with self.assertRaises(ValueError):
                bsc.decode(bad)
