"""Validate EC 467339. Word addresses are a hypothesis, not a pinout."""

import argparse
import csv
import hashlib
import os
from collections import Counter
from pathlib import Path

EXPECTED = {
    "8649803.BIN": "10ac4a821081f7f07234e7e9d9d7117fa8cb20328120b385a1b281170160930f",
    "8649804.BIN": "e367b16e1f977bfc42db724e52e7cf9475ad81f03039c6add7b0bc312227bb6a",
    "8649805.BIN": "7bb2f2a036c3aacf8ffd43875e3888cc08fa5a0ab318fd0c801751004dea4b82",
    "8649806.BIN": "3730593f1ca8554b6883adf708f734fb032b63de7670ad5a6d8248a3ef29ebf6",
}


def candidate_map(a, b, c, d):
    if any(len(x) != 4096 for x in (a, b, c, d)):
        raise ValueError('Expected four 4096-byte EPROMs')
    if Counter(b) != Counter({255: 3590, 126: 253, 254: 253}):
        raise ValueError('Invalid selector distribution')
    mapping = [(i, (a[i] << 1) | (v >> 7))
               for i, v in enumerate(b) if v != 255]
    if [n for _, n in mapping] != list(range(6, 512)):
        raise ValueError('Invalid block sequence')
    if mapping[0][0] != 0x784 or mapping[-2:] != [(0xfde, 510), (0xfdf, 511)]:
        raise ValueError('Unexpected lookup endpoints')
    if any(x != 255 and y == 255 for x, y in zip(a, b)):
        raise ValueError('Unexpected lookup content')
    blank = bytes([255]) * 8
    empty = [i//8 for i in range(0, 4096, 8) if c[i:i+8] == d[i:i+8] == blank]
    if empty != list(range(6)):
        raise ValueError('Unexpected empty blocks')
    if c.count(255) != 139 or any(x == 255 and y != 255 for x, y in zip(c, d)):
        raise ValueError('Unexpected FF pairs')
    return mapping


def verify(directory, csv_path=None):
    arrays = []
    for name, sha in EXPECTED.items():
        path = directory / name
        if not path.is_file():
            raise ValueError(f'Expected regular file {name}')
        data = path.read_bytes()
        if hashlib.sha256(data).hexdigest() != sha:
            raise ValueError(f'SHA-256 mismatch for {name}')
        arrays.append(data)
    mapping = candidate_map(*arrays)
    if csv_path:
        with open(csv_path, 'x', encoding='utf-8', newline='',
                  opener=lambda p, f: os.open(p, f, 0o600)) as stream:
            writer = csv.writer(stream)
            writer.writerow(['lookup_offset_hex', 'block_number_hex',
                             'candidate_ros_word_address_hex', 'patch_rom_offset_hex'])
            for i, n in mapping:
                writer.writerow([f'{i:03X}', f'{n:03X}', f'{i*8:04X}', f'{n*8:04X}'])
    return mapping


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('rom_directory', type=Path)
    parser.add_argument('--csv', type=Path)
    args = parser.parse_args()
    try:
        rows = verify(args.rom_directory, args.csv)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print(f'OK: {len(rows)} indici contigui da 6 a 511, sei blocchi vuoti')
