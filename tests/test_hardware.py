import hashlib
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from emulator.profile5288 import Profile5288, RAM_DIP, decode_status
from storage import Sector, labels, volume_info
from tools import verify_ros_patch as ros


def synthetic():
    a, b = [bytearray([255] * 4096) for _ in range(2)]
    for i, n in zip([*range(0x784, 0x784+504), 0xfde, 0xfdf], range(6,512)):
        a[i], b[i] = n >> 1, 126 | ((n & 1) << 7)
    c, d = bytearray(4096), bytearray(4096)
    for i in [*range(48), *range(49, 49+91*8, 8)]:
        c[i] = d[i] = 255
    return a, b, c, d


class HardwareTests(unittest.TestCase):
    def test_patch(self):
        rows = ros.candidate_map(*synthetic())
        self.assertEqual(len(rows), 506)
        self.assertEqual(rows[-2:], [(0xfde,510), (0xfdf,511)])

    def test_corruption(self):
        for lane, offset in [(0,0x784), (1,0xfdf), (2,0), (3,49)]:
            data = synthetic()
            data[lane][offset] ^= 1
            with self.assertRaises(ValueError):
                ros.candidate_map(*data)

    def test_hash_and_exclusive_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            hashes = {}
            for i, data in enumerate(synthetic()):
                (root/str(i)).write_bytes(data)
                hashes[str(i)] = hashlib.sha256(data).hexdigest()
            with patch.object(ros, 'EXPECTED', hashes):
                out = root/'map.csv'
                ros.verify(root, out)
                self.assertEqual(len(out.read_text().splitlines()), 507)
                with self.assertRaises(FileExistsError):
                    ros.verify(root, out)
                (root/'0').write_bytes(bytes(4096))
                with self.assertRaisesRegex(ValueError, 'SHA-256'):
                    ros.verify(root)

    def test_machine(self):
        for kib in (32,64,96,128,160,224,288):
            self.assertEqual(Profile5288(kib).main_storage_kib, kib)
        with self.assertRaises(ValueError):
            Profile5288(229)
        self.assertFalse(Profile5288().main_storage_confirmed)
        self.assertEqual([i for i, bits in enumerate(zip(*RAM_DIP.values()), 1)
                          if len(set(bits)) > 1], [3,4])
        self.assertEqual(Profile5288().terminal_count, 1)
        self.assertIsNone(Profile5288().protocol)

    def test_poc(self):
        self.assertEqual(decode_status(2, '28'), (2,8,None))
        self.assertEqual(decode_status(6, '1350'), (1,3,80))
        self.assertEqual(decode_status(6, '13FF'), (1,3,255))
        self.assertIsNone(decode_status(8, '0000'))
        for row, word in [(1,'1818'), (2,'181C'), (6,'13G0')]:
            with self.assertRaises(ValueError):
                decode_status(row, word)

    def test_surface(self):
        for surface, size, medium, extra, length in [
                (' ',' ', '1',' ',128), ('2','1','2',' ',256),
                ('M','2','2D','1',512), ('M','3','2D','9',1024)]:
            label = 'VOL1'.ljust(64)+extra+' '*6+surface+' '*3+size
            for enc in ['cp037','ascii']:
                s = Sector(0,0,0,0,7,0,128,1,label.ljust(128).encode(enc))
                self.assertEqual(volume_info(labels([s])),
                                 dict(medium=medium, sector_bytes=length,
                                      extra_label_cylinders=int(extra.strip() or 0)))
                self.assertIsNone(volume_info(labels([s._replace(kind=5)])))
