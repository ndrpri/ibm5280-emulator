"""Small two-pass IBM 5280 cross-assembler. Local syntax, fixed foreground layout."""
import argparse
from pathlib import Path
import re
import shlex
from struct import pack_into

from floppy import ENTRY, build_image, partition
from storage import save


def register(word):
    if not re.fullmatch(r'BR(?:[1-9][0-9]?|1[01][0-9]|12[0-7])', word):
        raise ValueError(f'Invalid register {word}')
    n = int(word[2:])
    if n < 32:
        raise ValueError('BR0..31 reserved in this profile')
    return n


def assemble(source):
    symbols, targets, instructions, initial = {}, {}, [], {}
    obj = None
    pc, cursor, stack = ENTRY, 0x200, 0x340
    keyboard = False
    upper_start = 0x500
    line = 0
    try:
        for line, raw in enumerate(source.splitlines(), 1):
            words = shlex.split(raw, comments=True)
            if not words:
                continue
            op, *args = words
            if op == '.name' and obj is None:
                name, = args
                if not re.fullmatch('[A-Z][A-Z0-9]{0,7}', name):
                    raise ValueError('Invalid program name')
                obj = partition(name)
                pack_into('>H', obj, 0x124, stack)
            elif obj is None:
                raise ValueError('Expected .name first')
            elif op == '.keybuf':
                # Experimental, not a full IBM .KBCRT. Reserve the entire
                # first data page for a shared CRBA/PRBA and 128 bytes for BR32.
                if keyboard or args or cursor != 0x200 or 32 in initial:
                    raise ValueError('Place .keybuf once before data and reserve BR32')
                keyboard = True
                cursor = 0x400
                obj[0x200:0x300] = b'\x40' * 256
                pack_into('>HH', obj, 0xac, 0x200, 0x200)
                obj[0xf4:0xf6] = bytes([0x20, 0x30])
                initial[32] = (line, '0x480')
            elif op == '.stack':
                value, = args
                stack = int(value, 0)
                if stack not in (0x320, 0x340, 0x3a0):
                    raise ValueError('Unsupported stack address')
                pack_into('>H', obj, 0x124, stack)
            elif op == '.data':
                value, = args
                start = int(value, 0)
                if start < cursor or not (0x200 <= start < ENTRY or 0x380 <= start < len(obj)):
                    raise ValueError('Invalid data origin')
                cursor = start
            elif op in ('.text', '.hex'):
                label, text = args
                data = bytes.fromhex(text) if op == '.hex' else text.encode('cp037')
                if cursor >= 0x380:
                    upper_start = min(upper_start, cursor)
                end = cursor + len(data)
                limit = ENTRY if cursor < ENTRY else len(obj)
                if keyboard:
                    limit = 0x480
                if not re.fullmatch('[A-Za-z_][A-Za-z_0-9]*', label):
                    raise ValueError('Invalid data label')
                if not data or end > limit or label in symbols:
                    raise ValueError('Duplicate label or text outside data area')
                symbols[label] = cursor
                obj[cursor:end] = data
                cursor = end
            elif op == '.br':
                reg, value = args
                n = register(reg)
                if n in initial:
                    raise ValueError('Duplicate register')
                initial[n] = (line, value)
            else:
                if op.endswith(':'):
                    label = op[:-1]
                    if not label or label in targets:
                        raise ValueError('Empty or duplicate label')
                    targets[label] = pc
                    if not args:
                        continue
                    op, *args = args
                instructions.append((line, pc, op, args))
                pc += 4
        if stack + 0x40 > upper_start:
            raise ValueError('Data overlaps stack area')
        if not instructions or pc > stack:
            raise ValueError('Empty code or code overlaps stack')
        for n, (line, value) in initial.items():
            value = symbols[value] if value in symbols else int(value, 0)
            if not 0 <= value <= 65535:
                raise ValueError('Word out of range')
            pack_into('>H', obj, 0x100+2*n, value)
        for line, addr, op, args in instructions:
            if op == 'CRTMM':
                translated = args[-1:] != ['NC']
                length, src, dest = map(register, args if translated else args[:-1])
                obj[addr:addr+4] = bytes([0xca, 2*length, 2*src, 2*dest+int(translated)])
            elif op == 'CALL' and args == ['CFLOAD01']:
                # SC21-7790-1, sample listing lines 341/365. CFA1 + 0140.
                if not keyboard:
                    raise ValueError('CFLOAD01 needs .keybuf for BR32')
                pack_into('>I', obj, addr, 0x0b000141)
            elif op == 'LOAD' and not args:
                pack_into('>I', obj, addr, 0x2e000000)
            elif op in ('DECR', 'GOTO', 'IF'):
                flag = 0
                if op == 'DECR':
                    reg, goto, label = args
                    if goto != 'GOTO':
                        raise ValueError('Expected GOTO')
                    head = 0x0600 + 2*register(reg)
                elif op == 'IF':
                    reg, condition, zero, goto, label = args
                    if condition not in ('IS', 'NOT') or zero != '0' or goto != 'GOTO':
                        raise ValueError('Expected IF BRn IS|NOT 0 GOTO label')
                    head = 0x0300 + 2*register(reg)
                    flag = int(condition == 'NOT')
                else:
                    label, = args
                    head = 0
                if label not in targets or targets[label] >= pc:
                    raise ValueError(f'Invalid target {label}')
                pack_into('>HH', obj, addr, head, targets[label] | flag)
            else:
                raise ValueError(f'Invalid instruction {op}')
    except ValueError as exc:
        raise ValueError(f'Line {line}: {exc}') from exc
    return name, bytes(obj)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path, nargs='+')
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--imd', type=Path)
    group.add_argument('--obj', type=Path)
    args = parser.parse_args()
    if len(args.source) > (19 if args.imd else 1):
        parser.error('One object or up to 19 programs per disk')
    objects = {}
    for path in args.source:
        if not path.is_file():
            parser.error('Regular source file required')
        try:
            name, code = assemble(path.read_text(encoding='utf-8'))
        except ValueError as exc:
            parser.error(f'{path}: {exc}')
        if name in objects:
            parser.error(f'Duplicate program {name}')
        objects[name] = code
    try:
        if args.imd:
            save(args.imd, build_image(2, 'ASM528', objects))
        else:
            save(args.obj, code)
    except FileExistsError:
        parser.error('Output already exists')


if __name__ == '__main__':
    main()
