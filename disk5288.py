"""Read-only export of a flat 306 x 4 x 32 x 256 disk with a basic index."""
import argparse
import csv
import hashlib
import io
from pathlib import Path
import re

from storage import save

BLOCK = 256
SIZE = 306 * 4 * 32 * BLOCK


def number(field, default=0):
    field = field.strip(' ')
    if not field:
        return default
    if not re.fullmatch('[0-9]+', field):
        raise ValueError('Malformed numeric field')
    return int(field)


def datasets(raw):
    """SC21-7788-4, basic index. GA21-9353-1, label positions 54–62."""
    if len(raw) != SIZE or raw[768:772].decode('cp037') != 'VOL1':
        raise ValueError('Unsupported volume')
    previous = 128
    for slot in range(249):
        pos = 896 + 128 * slot
        label = raw[pos:pos+128]
        s = label.decode('cp037')
        if s == 'D' + ' ' * 127:
            continue
        name = s[5:22].rstrip(' ')
        if (s[:4] != 'HDR1' or not re.fullmatch('[A-Z0-9_]{1,17}', name)
                or s[22:28].strip() != '256R' or s[33] != '1'
                or s[39] not in ' F' or s[44] != ' ' or s[73] != 'D'):
            raise ValueError(f'Unsupported label in slot {slot+1}')
        first, last, end = map(number, (s[28:33], s[34:39], s[74:79]))
        length = number(s[53:57], BLOCK)
        back = number(s[57:62])
        if not (previous < first <= end <= last+1 <= 38913 and first <= last):
            raise ValueError(f'Invalid or unordered extent in slot {slot+1}')
        previous = last
        # The disk profile uses one-based sector addresses. EOD is exclusive.
        start = (first-1)*BLOCK
        stop = (end-1)*BLOCK - back
        if not (0 <= back < BLOCK and start <= stop and length and
                (stop-start) % length == 0):
            raise ValueError(f'Invalid record boundary in slot {slot+1}')
        data = raw[start:stop]
        info = dict(slot=slot+1, nome=name, data_yymmdd=s[47:53], boe=first,
                    eoe=last, eod=end, scarto=back, offset=start, byte=len(data),
                    lrecl=length, record=len(data)//length,
                    sha256=hashlib.sha256(data).hexdigest())
        yield info, label, data


def preview(data, length):
    text = data.decode('cp037')
    if not text:
        return 'vuoto', ''
    if data[22:24] != b'\x01\x15' and sum(map(str.isprintable, text)) >= .90*len(text):
        lines = (text[i:i+length] for i in range(0, len(text), length))
        return 'record', ''.join(''.join(c if c.isprintable() else f'\\x{ord(c):02x}'
                                         for c in line) + '\n' for line in lines)
    strings = re.finditer(r'[ -~]{6,}', text)
    return 'stringhe', ''.join(f'{m.start():08X}  {m[0].rstrip()}\n'
                               for m in strings if m[0].strip())


def export(source, dest):
    if source.is_symlink() or not source.is_file():
        raise ValueError('Regular file required')
    raw = source.read_bytes()
    entries = list(datasets(raw))
    if not entries:
        raise ValueError('Empty index')
    dest.mkdir(mode=0o700)
    for folder in ('Dati', 'Etichette', 'Lettura'):
        (dest / folder).mkdir(mode=0o700)
    table = io.StringIO(newline='')
    writer = csv.DictWriter(table, [*entries[0][0], 'vista'])
    writer.writeheader()
    for info, label, data in entries:
        base = f"{info['slot']:03}_{info['nome']}"
        info['vista'], view = preview(data, info['lrecl'])
        save(dest / 'Dati' / (base+'.bin'), data)
        save(dest / 'Etichette' / (base+'.hdr'), label)
        save(dest / 'Lettura' / (base+'.txt'), view.encode())
        writer.writerow(info)
    save(dest / 'Catalogo.csv', table.getvalue().encode())
    save(dest / 'Origine.sha256', (hashlib.sha256(raw).hexdigest()+'  '+source.name+'\n').encode())
    return len(entries)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('dest', type=Path)
    args = parser.parse_args()
    print(export(args.source, args.dest))
