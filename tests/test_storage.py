import tempfile
import unittest
from pathlib import Path

from storage import Sector, decode, extract_single, labels, save, signature


def sector(c, r, data):
    return Sector(c, 0, c, 0, r, 3, len(data), 1, data)


def sample():
    label = bytearray(b' ' * 128)
    label[:9] = b'HDR1 DEMO'
    label[22:27] = b'  256'
    label[28:33] = b'01015'
    label[34:39] = b'02001'
    label[74:79] = b'02002'
    return [sector(0, 8, bytes(label)), sector(2, 1, b'B'*256),
            sector(1, 15, b'A'*256), sector(2, 2, b'C'*256)]


class StorageTests(unittest.TestCase):
    def test_maps(self):
        raw = b'IMD\x1a' + bytes([3, 5, 193, 1, 255, 7, 2, 0, 0, 1, 8, 65])
        self.assertEqual(decode(raw), [Sector(5, 1, 2, 0, 7, 3, 256, 8, b'A'*256)])

    def test_invalid(self):
        for raw in (b'', b'IMD', b'IMD\x1a\x01', b'IMD\x1a'+bytes([0,0,0,1,1,1,9]),
                    b'IMD\x1a'+bytes([0,0,0,1,1,1,1,42])):
            with self.assertRaises(ValueError):
                decode(raw)

    def test_status(self):
        header = b'IMD\x1a'+bytes([0,0,0,1,0,7])
        self.assertIsNone(decode(header+b'\0')[0].data)
        normal = signature(decode(header+b'\1'+b'Z'*128))
        self.assertEqual(normal, signature(decode(header+b'\2Z')))
        for kind in (4, 6, 8):
            self.assertNotEqual(normal, signature(decode(header+bytes([kind,90]))))

    def test_double_directory(self):
        data = b'DDR1'.ljust(128) + 'HDR1'.ljust(128).encode('cp037')
        entries = labels([sector(0, 1, data)._replace(side=1, h=1)])
        self.assertEqual([(o,e,l[:4]) for _,o,e,l in entries],
                         [(0,'ascii','DDR1'), (128,'cp037','HDR1')])

    def test_end_exclusive(self):
        self.assertEqual(extract_single(sample(), 'DEMO'), b'A'*256+b'B'*256)

    def test_unsafe_extent(self):
        lab, b, a, end = sample()
        for bad in ([lab,a,end], [lab,a,b,b], [lab,b,a._replace(kind=5)],
                    [lab,b,a._replace(kind=3)], [lab,b,a._replace(c=4)],
                    [lab._replace(data=b'DDR1'+lab.data[4:]),a,b]):
            with self.assertRaises(ValueError):
                extract_single(bad, 'DEMO')

    def test_no_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)/'out'
            save(p, b'first')
            with self.assertRaises(FileExistsError):
                save(p, b'new')
            self.assertEqual(p.read_bytes(), b'first')
