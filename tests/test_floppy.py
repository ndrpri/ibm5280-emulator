from struct import unpack_from
import unittest

from floppy import image, program
from storage import decode, extract_single, labels


class DisketteTests(unittest.TestCase):
    def setUp(self):
        self.sectors = decode(image())

    def test_geometry(self):
        self.assertEqual(len(self.sectors), 1166)
        self.assertEqual(sum(s.size for s in self.sectors), 295168)
        self.assertEqual([(s.track, s.side, s.r, s.mode, s.size, s.kind)
                          for s in self.sectors],
                         [(c, 0, r, 0, 256 if c else 128, 4 if not c and r >= 10 else 1)
                          for c in range(77) for r in range(1, 16 if c else 27)])

    def test_directory(self):
        self.assertEqual([(s.r, t[:4], t[28:33], t[34:39], t[74:79])
                          for s, _, _, t in labels(self.sectors) if t.startswith('HDR1')],
                         [(8,'HDR1','01001','01005','01006'),
                          (9,'HDR1','01006','01010','01011')])
        self.assertEqual(self.sectors[6].data[:10].decode('cp037'), 'VOL1LAB528')
        self.assertFalse(any(any(s.data) for s in self.sectors[36:]))

    def test_objects(self):
        for name in ('PROMPT', 'CIAO'):
            raw = extract_single(self.sectors, name)
            self.assertEqual(raw, program(name))
            self.assertEqual(raw[:8].decode('cp037').strip(), name)
            self.assertEqual(raw[21]*256, len(raw))
            entry = int.from_bytes(raw[16:18], 'big')
            self.assertEqual(entry, 768)
            if name == 'CIAO':
                self.assertEqual(raw[entry:entry+8], bytes.fromhex('cac4c2c106c60304'))
                dest, src, length, count = unpack_from('>4H', raw, 448)
                self.assertEqual((dest, count), (514, 65535))
                self.assertEqual(raw[src:src+length+1].decode('cp037'), 'CIAO MONDO - IBM 5288')
                entry += 8
            self.assertEqual(unpack_from('>3I', raw, entry), (0x2e000000, entry, entry))

    def test_reproducible(self):
        self.assertEqual(image(), image())


class ReadbackTests(unittest.TestCase):
    def test_equivalent_compression(self):
        from floppy import compare_readback
        header, body = image().split(b'\x1a', 1)
        # 5-byte track header + 26 IDs, then 128 identical blanks.
        raw = b'IMD comment\x1a' + body[:31] + b'\x02\x40' + body[160:]
        self.assertEqual(compare_readback(raw), [])

    def test_lost_mark_and_corruption(self):
        from floppy import compare_readback
        raw = bytearray(image())
        start = raw.index(26) + 1 + 31
        raw[start + 9*129] = 2
        raw[start + 8*129 + 10] ^= 1
        self.assertEqual(compare_readback(raw), [
            ((0, 0, 9), 'data'), ((0, 0, 10), 'read status or deleted mark')])

    def test_duplicate(self):
        from floppy import compare_readback
        raw = bytearray(image())
        raw[raw.index(26) + 6] = 2
        with self.assertRaisesRegex(ValueError, 'Duplicate'):
            compare_readback(raw)


class Format7Tests(unittest.TestCase):
    def test_geometry_and_free_labels(self):
        from floppy import compare_readback
        raw = image(7)
        sectors = decode(raw)
        self.assertEqual(compare_readback(raw, 7), [])
        self.assertEqual(len(sectors), 4004)
        for i, s in enumerate(sectors):
            t, r = divmod(i, 26)
            self.assertEqual((s.track, s.side, s.r), (t//2, t%2, r+1))
            self.assertEqual((s.mode, s.size), (3, 256) if t else (0, 128))
            self.assertEqual(s.kind in (3, 4), 9 <= i < 52)
        self.assertEqual(sum(s.size//128 for s in sectors if s.kind == 4), 69)

    def test_directory_and_objects(self):
        from storage import volume_info
        sectors = decode(image(7))
        labs = list(labels(sectors))
        self.assertEqual(volume_info(labs), dict(medium='2D', sector_bytes=256,
                                                 extra_label_cylinders=0))
        headers = [lab for _, _, _, lab in labs if lab.startswith('HDR1')]
        self.assertEqual([lab[5:22].strip() for lab in headers], ['PROMPT', 'CIAO'])
        for lab in headers:
            start, end = int(lab[31:33]), int(lab[77:79])
            data = b''.join(s.data for s in sectors if (s.track, s.side) == (1, 0)
                            and start <= s.r < end)
            self.assertEqual(data, program(lab[5:22].strip()))


class ShowTests(unittest.TestCase):
    def test_screen_from_object(self):
        from floppy import SHOW, compare_readback
        raw = image(show=True)
        self.assertEqual(compare_readback(raw, show=True), [])
        disk = decode(raw)
        self.assertEqual(extract_single(disk, 'CIAO'), program('CIAO'))
        obj = extract_single(disk, 'SHOW')
        self.assertEqual(len(obj), 1280)
        pc = int.from_bytes(obj[16:18], 'big')
        for row, line in enumerate(SHOW, 2):
            op, length, source, dest = obj[pc:pc+4]
            self.assertEqual((op, dest & 1, source & 1), (202, 1, 0))
            pos, addr, n = [unpack_from('>H', obj, 256+(r & 254))[0]
                            for r in (dest, source, length)]
            self.assertEqual((pos, n), (row*256+3, 35))
            self.assertEqual(obj[addr:addr+n+1].decode('cp037'), line.center(36))
            pc += 4
        self.assertEqual(unpack_from('>BBHI', obj, pc), (6, 234, pc, 0x2e000000))


class MultiTrackTests(unittest.TestCase):
    def test_single_side_full_directory(self):
        from floppy import build_image
        from storage import decode, extract_single
        objects = {f'P{i}': bytes([i])*1280 for i in range(19)}
        sectors = decode(build_image(2, 'TEST19', objects))
        self.assertEqual(len(sectors), 1166)
        for name, obj in objects.items():
            self.assertEqual(extract_single(sectors, name), obj)
        with self.assertRaises(ValueError):
            build_image(2, 'TEST20', {**objects, 'EXTRA': bytes(256)})
        with self.assertRaises(ValueError):
            build_image(7, 'TEST19', objects)
