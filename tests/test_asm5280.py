from pathlib import Path
from struct import unpack_from
import unittest

from asm5280 import assemble
from floppy import build_image, program
from storage import decode, extract_single

EXAMPLES = Path(__file__).resolve().parents[1] / 'examples'


def example(name):
    return assemble((EXAMPLES / (name + '.asm')).read_text(encoding='utf-8'))[1]


class AssemblyTests(unittest.TestCase):
    def test_existing_programs(self):
        for name in ('CIAO', 'SHOW'):
            self.assertEqual(example(name), program(name))

    def test_binary_zero_branches(self):
        _, data = assemble('.name TEST\nIF BR96 IS 0 GOTO end\n'
                           'IF BR96 NOT 0 GOTO end\nend: LOAD')
        self.assertEqual(data[768:776], bytes.fromhex('03c0030803c00309'))
        for condition in ('IS 1', 'EQ 0', 'NOT 0x0'):
            with self.assertRaises(ValueError):
                assemble(f'.name TEST\na: IF BR96 {condition} GOTO a')

    def test_forward_reference(self):
        _, data = assemble('.name TEST\nGOTO done\ndone: LOAD')
        self.assertEqual(data[768:776], bytes.fromhex('000003042e000000'))

    def test_errors(self):
        for bad in ['LOAD x', 'GOTO missing', '.br BR99 65536', '.br BR18 1',
                    'x: LOAD\nx: LOAD', 'DECR BR128 GOTO x', 'FAKE', 'LOAD\n'*17,
                    '.data 0x2ff\n.text bad "XX"', '.br BR32 missing']:
            with self.subTest(bad=bad), self.assertRaisesRegex(ValueError, 'Line'):
                assemble('.name TEST\n' + bad + '\nLOAD')

    def test_orbita_frames(self):
        disk = build_image(2, 'ASM528', {n: example(n) for n in ('ORBITA', 'SHOW')})
        obj = extract_single(decode(disk), 'ORBITA')
        pc = 0x300
        regs = list(unpack_from('>128H', obj, 256))
        frames = []
        # Trace only this demo. Collapse self-branch delay loops.
        for _ in range(60):
            op, a, b, c = obj[pc:pc+4]
            if op == 0x2e:
                break
            if op == 0xca:
                pos, start, size = regs[c//2], regs[b//2], regs[a//2]+1
                self.assertEqual(size, 36)
                row = obj[start:start+size].decode('cp037')
                if pos == 0x0403:
                    frames.append(row.index('(' if '(' in row else '<'))
            else:
                self.assertEqual(op, 6)
                target = b*256+c
                if target == pc:
                    regs[a//2] = 0
                else:
                    regs[a//2] -= 1
                    if regs[a//2]:
                        pc = target
                        continue
            pc += 4
        self.assertEqual(pc, 0x334)
        self.assertEqual(frames, [1, 3, 5, 7, 9]*4)


def video_writes(name):
    data = example(name)
    regs = unpack_from('>128H', data, 256)
    assert regs[18] == 0x3a0
    for pc in range(0x300, 0x3a0, 4):
        op, size, src, dst = data[pc:pc+4]
        if op != 0xca:
            assert op == 6 and data[pc+4:pc+8] == bytes.fromhex('2e000000')
            return
        assert not (size & 1 or src & 1)
        start, length = regs[src//2], regs[size//2]+1
        assert (0x200 <= start < start+length <= 0x300 or
                0x400 <= start < start+length <= 0x500)
        pos = regs[dst//2]
        row, col = divmod(pos, 256)
        assert 2 <= row <= 24 and 1 <= col <= 81-length
        yield row, col, bool(dst & 1), data[start:start+length]


class VideoTests(unittest.TestCase):
    def test_native_table(self):
        writes = list(video_writes('CHARSET'))
        self.assertEqual(len(writes), 35)
        self.assertEqual([(r, c, data) for r, c, tr, data in writes if not tr],
                         [(i+4, 12, bytes(range(16*i, 16*i+16))) for i in range(16)])
        for i in range(16):
            self.assertEqual(writes[2+2*i],
                             (4+i, 7, True, bytes([32])+f'{i:X}0 '.encode('cp037')))

    def test_attribute_table(self):
        writes = list(video_writes('ATTRIB'))
        self.assertEqual(len(writes), 12)
        self.assertTrue(all(w[2] for w in writes))
        for i in range(32):
            row, col, _, data = writes[i//4]
            self.assertEqual((row, col), (5+i//4, 5))
            j = i%4*8
            self.assertEqual(data[j:j+8], f'{32+i:02X}'.encode('cp037') +
                             bytes([32+i])+b'\xc1\x82\xf1\x20\x40')

    def test_raw_validation(self):
        for bad in ('.hex x "fg"', '.hex x "a"', '.stack 0x3a0\n.data 0x380\n.text x Z',
                    'CRTMM BR96 BR97 BR98 XX'):
            with self.assertRaises(ValueError):
                assemble('.name TEST\n'+bad+'\nLOAD')


class KeyboardProbeTests(unittest.TestCase):
    def test_buffers(self):
        for name in ('UNO', 'DUE'):
            code = example(name)
            self.assertEqual(len(code), 1280)
            self.assertEqual(unpack_from('>HH', code, 0xac), (0x200, 0x200))
            self.assertEqual(code[0xf4:0xf6], bytes([32, 48]))
            self.assertEqual(code[0x200:0x300], b'@'*256)
            self.assertEqual(unpack_from('>H', code, 0x140), (0x480,))
            self.assertEqual(code[0x480:], bytes(128))
            src, size = unpack_from('>HH', code, 0x1c2)
            self.assertEqual(src, 0x400)
            self.assertTrue(code[src:src+size+1].decode('cp037').startswith(name+' - '))
            self.assertEqual(code[0x300:0x314], example('CIAO')[0x300:0x314])

    def test_overlap(self):
        for bad in ['.br BR32 0', '.keybuf', '.data 0x480\n.text bad X',
                    '.text 0x480 BAD', '.data 0x200']:
            with self.assertRaises(ValueError):
                assemble('.name ERR\n.keybuf\n'+bad+'\nLOAD')

    def test_common_prompt(self):
        obj = example('VIAIBM')
        self.assertEqual(obj[0x308:0x310], bytes.fromhex('0b00014100000308'))
        self.assertEqual(obj[0x400:0x416].decode('cp037'), 'VIA IBM - CARICARE UNO')
        self.assertEqual(obj[0x140:0x142], b'\x04\x80')
        with self.assertRaises(ValueError):
            assemble('.name ERR\nCALL CFLOAD01')
