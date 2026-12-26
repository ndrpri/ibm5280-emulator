import tempfile
import unittest
from pathlib import Path

from disk5288 import SIZE, datasets, export


class DiskTest(unittest.TestCase):
    def setUp(self):
        self.raw = bytearray(SIZE)
        self.put(768, 'VOL1')
        self.put(896, ('D' + ' '*127)*249)
        self.raw[32768:33280] = b'Z'*512
        self.label(0, 129, 130, 131, 80, 32)
        self.label(2, 131, 131, 131, 80, 0)

    def put(self, offset, text):
        self.raw[offset:offset+len(text)] = text.encode('cp037')

    def label(self, slot, first, last, end, size, back):
        pos = 896+128*slot
        self.put(pos, 'HDR1 SAMPLE')
        self.put(pos+22, f'  256R{first:05}1{last:05}')
        self.put(pos+53, f'{size:4}{back:5}')
        self.put(pos+73, f'D{end:05}')

    def test_partial_block_and_empty(self):
        first, empty = datasets(self.raw)
        self.assertEqual(first[0]['record'], 6)
        self.assertEqual(first[2], b'Z'*480)
        self.assertEqual(empty[2], b'')
        self.assertEqual(empty[0]['slot'], 3)

    def test_reject_invalid(self):
        for fields in [(130, 131, 131, 256, 0), (131, 131, 133, 256, 0),
                       (131, 131, 132, 80, 0), (131, 131, 131, 80, 80)]:
            self.label(2, *fields)
            with self.assertRaises(ValueError):
                list(datasets(self.raw))
        self.put(901, '../bad')
        with self.assertRaisesRegex(ValueError, 'Unsupported label'):
            list(datasets(self.raw))

    def test_export_exclusive(self):
        with tempfile.TemporaryDirectory() as tmp:
            src, dst = Path(tmp)/'fake.dsk', Path(tmp)/'out'
            src.write_bytes(self.raw)
            self.assertEqual(export(src, dst), 2)
            self.assertEqual((dst/'Dati/001_SAMPLE.bin').read_bytes(), b'Z'*480)
            with self.assertRaises(FileExistsError):
                export(src, dst)
            self.assertEqual(src.read_bytes(), self.raw)
