"""Generate an experimental IBM 5280 data diskette entirely from source."""
import argparse
from pathlib import Path
from struct import pack, pack_into

from storage import decode, save

ENTRY = 0x300
MESSAGE = 'CIAO MONDO - IBM 5288'
NAMES = ('PROMPT', 'CIAO')


SHOW = (
    "--------- IBM 5280 ---------",
    "55555   22222    888    888 ",
    "5           2   8   8  8   8",
    "55555   22222    888    888 ",
    "    5   2       8   8  8   8",
    "55555   22222    888    888 ",
    "5288  +  DEMO   /   17 DIC 2026",
)


def partition(name):
    obj = bytearray(5 * 256)
    obj[:8] = name.ljust(8).encode('cp037')
    # Partition control area, GA21-9353-1 pp. 61-66.
    pack_into('>H', obj, 0x10, ENTRY)
    obj[0x15] = len(obj) // 256
    obj[0x1c] = 3
    obj[0x1e:0x23] = ' $.,'.encode('cp037') + bytes([3])
    pack_into('>H', obj, 0x42, 0x80)  # keyboard/display IOB
    # Tentative initialization based on common values in diskette programs.
    obj[0x0a] = obj[0x81] = 0x10
    obj[0x9c] = 8
    obj[0xb4:0xb6] = ' 0'.encode('cp037')
    obj[0xbe] = obj[0xf8] = 0x40
    obj[0xca] = 2
    obj[0x130] = 0x70
    pack_into('>H', obj, 0x124, 0x320)  # BR18, stack space before work area
    return obj


def program(name):
    """Fixed layout for display probes. This is not a general assembler."""
    if name not in (*NAMES, 'SHOW'):
        raise ValueError('Unknown probe')
    obj = partition(name)
    code = bytearray()
    if name == 'CIAO':
        msg = MESSAGE.encode('cp037')
        obj[0x200:0x200+len(msg)] = msg
        # BR96..99: row/col, source, length minus one, finite counter.
        pack_into('>4H', obj, 0x1c0, 0x0202, 0x200, len(msg)-1, 65535)
        code += bytes([0xca, 98*2, 97*2, 96*2+1])  # CRTMM with translation
        code += pack('>BBH', 0x06, 99*2, ENTRY+4)  # DECR BR99 GOTO delay
    elif name == 'SHOW':
        # Seven independent CRTMM instructions, no assumed line wrapping.
        # BR96..116 hold (row/column, source, length-1) triples.
        pack_into('>H', obj, 0x124, 0x340)
        for i, line in enumerate(SHOW):
            addr = 0x380 + i*36
            reg = 96 + 3*i
            obj[addr:addr+36] = line.center(36).encode('cp037')
            pack_into('>3H', obj, 0x100+2*reg, ((i+2)<<8)+3, addr, 35)
            code += bytes([0xca, 2*reg+4, 2*reg+2, 2*reg+1])
        pack_into('>H', obj, 0x1ea, 65535)  # BR117
        code += pack('>BBH', 0x06, 234, ENTRY+len(code))
    # LOAD without a parameter address asks for keyboard input.
    prompt = ENTRY + len(code)
    code += pack('>I', 0x2e000000)
    code += pack('>HH', 0, prompt) * 2  # both LOAD continuations
    obj[ENTRY:ENTRY+len(code)] = code
    return bytes(obj)


def record(fields):
    text = bytearray(b'\x40' * 128)
    for pos, value in fields.items():
        text[pos:pos+len(value)] = value.encode('cp037')
    return bytes(text)


def format7(index, data):
    out = bytearray(b'IMD 1.18: 17/12/2026 00:00:00\r\nIBM 5280 LAB528 FORMAT 7\r\n\x1a')
    for c in range(77):
        for h in range(2):
            fm = (c, h) == (0, 0)
            out.extend([0 if fm else 3, c, h, 26, 0 if fm else 1])
            out.extend(range(1, 27))
            for r in range(1, 27):
                if c == 0 and (h == 1 or r > len(index)):
                    # Each unused side 1 sector holds two free labels.
                    out.extend([4, 0xc4])
                elif fm:
                    out.append(1)
                    out.extend(index[r-1])
                elif (c, h) == (1, 0) and r <= len(data):
                    out.append(1)
                    out.extend(data[r-1])
                else:
                    out.extend([2, 0])
    return bytes(out)


def image(fmt=2, *, show=False):
    if show and fmt != 2:
        raise ValueError('SHOW requires Diskette 1')
    names = ('SHOW', 'CIAO') if show else NAMES
    if fmt not in (2, 7):
        raise ValueError('Unsupported diskette format')
    return build_image(fmt, volume_id='DEMO88' if show else 'LAB528',
                       objects={name: program(name) for name in names})


def build_image(fmt, volume_id, objects):
    names = tuple(objects)
    if fmt not in (2, 7) or not 1 <= len(names) <= (19 if fmt == 2 else 2) or len(volume_id) != 6:
        raise ValueError('Invalid disk layout')
    # No IPL code. Only the files below occupy data sectors.
    index = [b'\x40' * 128] + [b'\x40' * 80 + bytes(48)] * 5
    index[4] = record({0: 'ERMAP'})[:80] + bytes(48)
    volume = {0: 'VOL1' + volume_id, 24: 'IBM5280', 75: '101', 79: 'W'}
    if fmt == 7:
        volume[71] = 'M'
    index.append(record(volume)[:80] + bytes(48) if fmt == 7 else record(volume))
    data = []
    for name in names:
        obj = objects[name]
        if not 1 <= len(name) <= 8 or not obj or len(obj) % 256:
            raise ValueError('Invalid object or name')
        first = len(data)+1
        data.extend(obj[i:i+256] for i in range(0, len(obj), 256))
        last = len(data)
        if fmt == 7 and last >= 15:
            raise ValueError('Format 7 generator limited to first data track')
        if fmt == 2 and last > 76*15-2:
            raise ValueError('Reserved diskette sectors')

        def address(n):
            track, sector = divmod(n-1, 15)
            return f'{track+1:02}0{sector+1:02}'

        fields = {0: 'HDR1', 5: name, 24: '256R', 28: address(first),
                  33: '1', 34: address(last), 43: 'I', 54: '256',
                  73: 'D', 74: address(last+1)}
        if fmt == 7:
            fields[95] = 'IBM5280'
        index.append(record(fields))
    if fmt == 7:
        return format7(index, data)
    index.extend([b'\xc4'*128] * (26-len(index)))
    data.extend([bytes(256)] * (76*15-len(data)))
    out = bytearray(b'IMD 1.18: 16/12/2026 00:00:00\r\nIBM 5280 synthetic lab v1\x1a')
    if volume_id != 'LAB528':
        header = f'IMD 1.18: 17/12/2026 00:00:00\r\nIBM 5288 {volume_id}\x1a'
        out = bytearray(header.encode('ascii'))
    for track in range(77):
        start = (track-1)*15
        blocks = data[start:start+15] if track else index
        out.extend([0, track, 0, len(blocks), int(track != 0)])
        out.extend(range(1, len(blocks)+1))
        for r, block in enumerate(blocks, 1):
            # Unused directory slots have a deleted data address mark.
            if not track and r >= 8 + len(names):
                out.extend([4, 0xc4])
                continue
            out.append(1)
            out.extend(block)
    return bytes(out)


def compare_readback(raw, fmt=2, *, show=False):
    """Compare LAB528 with ImageDisk output without printing payload bytes."""
    def index(sectors):
        result = {}
        for sector in sectors:
            key = sector.track, sector.side, sector.r
            if key in result:
                raise ValueError(f'Duplicate track/side/sector {key}')
            result[key] = sector
        return result

    expected = index(decode(image(fmt, show=show)))
    observed = index(decode(raw))
    changes = []
    for key in sorted(expected.keys() | observed.keys()):
        if key not in observed:
            changes.append((key, 'missing'))
        elif key not in expected:
            changes.append((key, 'unexpected'))
        else:
            a, b = expected[key], observed[key]
            if a[2:7] != b[2:7]:
                changes.append((key, 'mapping, mode or size'))
            elif (a.kind+1)//2 != (b.kind+1)//2:
                changes.append((key, 'read status or deleted mark'))
            elif a.data != b.data:
                changes.append((key, 'data'))
    return changes


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--format', type=int, choices=(2, 7), default=2)
    parser.add_argument('--show', action='store_true', help='Diskette 1 with SHOW and CIAO')
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument('output', type=Path, nargs='?')
    action.add_argument('--check', type=Path, help='Compare a readback with LAB528')
    args = parser.parse_args()
    if args.show and args.format != 2:
        parser.error('--show requires format 2')
    if args.check is None:
        save(args.output, image(args.format, show=args.show))
    else:
        if not args.check.is_file():
            parser.error('Regular file required')
        try:
            differences = compare_readback(args.check.read_bytes(), args.format, show=args.show)
        except ValueError as exc:
            parser.error(str(exc))
        if differences:
            for address, reason in differences[:12]:
                print(address, reason)
            raise SystemExit(f'{len(differences)} differing sectors')
        if args.show:
            print('DEMO88 OK: 1166 matching sectors, including 17 deleted marks')
        elif args.format == 7:
            print('LAB528 format 7 OK: 4004 matching sectors, including 43 deleted marks')
        else:
            print('LAB528 v1 OK: 1166 matching sectors, including 17 deleted marks')
