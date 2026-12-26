"""Read-only inventory of disk images. Keep returned paths and hashes private."""
import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import re
import struct
from typing import NamedTuple


class Sector(NamedTuple):
    track: int
    side: int
    c: int
    h: int
    r: int
    mode: int
    size: int
    kind: int
    data: bytes | None


def decode(raw):
    header, sep, body = raw.partition(b'\x1a')
    if not sep or not header.startswith(b'IMD'):
        raise ValueError('Invalid IMD header')
    pos = 0

    def take(n):
        nonlocal pos
        pos += n
        if pos > len(body):
            raise ValueError('Truncated IMD')
        return body[pos-n:pos]

    sectors = []
    while pos < len(body):
        mode, track, flags, count, code = take(5)
        if mode > 5 or not count or (code > 6 and code != 255):
            raise ValueError('Unsupported track')
        side = flags & 63
        ids = take(count)
        cs = take(count) if flags & 128 else [track] * count
        hs = take(count) if flags & 64 else [side] * count
        sizes = (struct.unpack(f'<{count}H', take(2*count)) if code == 255
                 else [128 << code] * count)
        for c, h, r, size in zip(cs, hs, ids, sizes):
            kind = take(1)[0]
            if kind > 8 or not size:
                raise ValueError('Invalid sector')
            data = None
            if kind:
                data = take(size) if kind % 2 else take(1) * size
            sectors.append(Sector(track, side, c, h, r, mode, size, kind, data))
    return sectors


def signature(sectors):
    digest = hashlib.sha256()
    for s in sorted(sectors, key=lambda x: x[:7]):
        digest.update(struct.pack('<6BHB', *s[:7], (s.kind+1)//2))
        digest.update(s.data or b'')
    return digest.hexdigest()


def labels(sectors):
    for s in sectors:
        if s.track or not s.data or (not s.side and s.r < 7):
            continue
        for offset in range(0, s.size-127, 128):
            record = s.data[offset:offset+128]
            for enc in ('cp037', 'ascii'):
                label = record.decode(enc, 'replace')
                if label[:4] in ('VOL1', 'HDR1', 'DDR1'):
                    yield s, offset, enc, label
                    break


def volume_info(labs):
    """GA21-9182-5 pp.35-36. Positions in this edition start at one."""
    matches = [(s, lab) for s, offset, _, lab in labs if not s.side and
               s.r == 7 and offset == 0 and lab.startswith('VOL1')]
    if len(matches) != 1 or matches[0][0].kind not in (1, 2):
        return None
    label = matches[0][1]
    medium = {' ': '1', '2': '2', 'M': '2D'}.get(label[71])
    size = {' ': 128, '1': 256, '2': 512, '3': 1024}.get(label[75])
    extra = label[64]
    cylinders = 0 if extra == ' ' else (
        int(extra) if medium == '2D' and extra in '123456789' else None)
    return dict(medium=medium, sector_bytes=size, extra_label_cylinders=cylinders)


def extract_single(sectors, name):
    """Only unremapped, contiguous 15 x 256 single-sided data tracks."""
    matches = [(s, lab) for s, _, _, lab in labels(sectors)
               if lab.startswith('HDR1') and lab[5:22].strip() == name]
    if len(matches) != 1 or matches[0][0].kind not in (1, 2):
        raise ValueError('Missing, ambiguous or suspect label')
    lab = matches[0][1]

    def position(addr):
        if not re.fullmatch('[0-9]{2}0[0-9]{2}', addr):
            raise ValueError('Invalid address')
        track, r = int(addr[:2]), int(addr[3:])
        if not 1 <= track <= 76 or not 1 <= r <= 15:
            raise ValueError('Address out of range')
        return (track-1)*15 + r-1

    start, last, stop = map(position, (lab[28:33], lab[34:39], lab[74:79]))
    if not start < stop <= last+1 or lab[22:27].strip() != '256':
        raise ValueError('Unsupported extent')
    blocks = {}
    for s in sectors:
        if s.side or s.h or s.c != s.track:
            raise ValueError('Unsupported mapping')
        if not s.track:
            continue
        index = position(f'{s.track:02}0{s.r:02}')
        if s.size != 256 or index in blocks:
            raise ValueError('Unsupported geometry or duplicate')
        blocks[index] = s
    result = bytearray()
    for i in range(start, stop):
        if i not in blocks or blocks[i].kind not in (1, 2):
            raise ValueError('Missing, deleted or suspect data sector')
        result.extend(blocks[i].data)
    return bytes(result)


def inspect(path):
    raw = path.read_bytes()
    info = dict(path=str(path), size=len(raw), sha256=hashlib.sha256(raw).hexdigest())
    if path.suffix.lower() == '.imd':
        sectors = decode(raw)
        labs = list(labels(sectors))
        info.update(vol1=volume_info(labs), signature=signature(sectors), sectors=len(sectors),
                    status=Counter(s.kind for s in sectors),
                    geometry=Counter(f'{s.mode}/{s.size}' for s in sectors),
                    labels=Counter(l[:4] for _, _, _, l in labs),
                    volume=next((e for s, o, e, l in labs if not s.side and
                                 s.r == 7 and o == 0 and l.startswith('VOL1')), None))
    elif path.suffix.lower() == '.dsk':
        info['markers'] = {}
        for tag in ('IPL08', 'VOL1', 'HDR1', 'DDR1', 'SYSLIST', 'SEDIT'):
            key = tag.encode('cp037')
            info['markers'][tag] = dict(first=raw.find(key), count=raw.count(key))
    elif raw.startswith(b'\xeeMFM'):
        info['parameters'] = dict(re.findall(
            r'--(cylinders|heads|sector_length|sectors|format) ([\w,]+)',
            raw[:512].decode('ascii', 'replace')))
    return info


def save(path, data):
    with open(path, 'xb', opener=lambda p, f: os.open(p, f, 0o600)) as f:
        f.write(data)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('action', choices=['info', 'verify', 'extract'])
    parser.add_argument('paths', nargs='+', type=Path)
    parser.add_argument('--name')
    parser.add_argument('-o', type=Path)
    args = parser.parse_args()
    if any(not p.is_file() for p in args.paths):
        parser.error('Regular files only')
    if args.action == 'extract':
        if len(args.paths) != 1 or not args.name or not args.o:
            parser.error('Specify one IMD, --name and -o')
        save(args.o, extract_single(decode(args.paths[0].read_bytes()), args.name))
    elif args.action == 'verify':
        if len(args.paths) != 1:
            parser.error('Specify one manifest')
        for row in json.loads(args.paths[0].read_text()):
            path = Path(row['path'])
            if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != row['sha256']:
                raise SystemExit('Missing or changed input')
        print('OK')
    else:
        data = json.dumps([inspect(p) for p in sorted(args.paths)], indent=2)
        if args.o:
            save(args.o, data.encode())
        else:
            print(data)


if __name__ == '__main__':
    main()
