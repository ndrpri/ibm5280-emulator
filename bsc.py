"""Offline BSC transparent text experiment, not a serial port driver."""
import argparse
from pathlib import Path
from string import ascii_uppercase, digits
from storage import save

START = b'\x10\x02'
END = b'\x10\x03'
DLE = b'\x10'


def test_data(number):
    # SC34-0247-1, SYSBOLT, page 7-4
    return (ascii_uppercase + digits).encode('cp037') + bytes(range({21:84, 22:108}[number]))


def crc16(data):
    value = 0
    for byte in data:
        value ^= byte
        for _ in range(8):
            value = (value >> 1) ^ (0xa001 if value & 1 else 0)
    return value.to_bytes(2, 'little')


def encode(data):
    # Candidate BCC convention for one transparent, final, headerless block.
    return START + data.replace(DLE, DLE*2) + END + crc16(data + END[1:])


def decode(block):
    if len(block) < 6 or not block.startswith(START) or block[-4:-2] != END:
        raise ValueError('Missing delimiters')
    body = block[2:-4]
    data = body.replace(DLE*2, DLE)
    if data.replace(DLE, DLE*2) != body:
        raise ValueError('Invalid DLE escape')
    if crc16(data + END[1:]) != block[-2:]:
        raise ValueError('BCC mismatch')
    return data


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['test21', 'test22', 'encode', 'decode'])
    parser.add_argument('-i', type=Path)
    parser.add_argument('-o', type=Path, required=True)
    args = parser.parse_args()
    if args.action.startswith('test'):
        if args.i:
            parser.error('No input expected')
        result = encode(test_data(int(args.action[-2:])))
    else:
        if not args.i or not args.i.is_file():
            parser.error('Supply one regular file with -i')
        result = (encode if args.action == 'encode' else decode)(args.i.read_bytes())
    save(args.o, result)
