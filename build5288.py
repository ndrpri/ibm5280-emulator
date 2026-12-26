"""Generate a self-contained offline emulator from synthetic examples."""
import base64
import json
from pathlib import Path
import sys

from asm5280 import assemble
from storage import save

ROOT = Path(__file__).parent


def bundle():
    programs = {}
    for stem in ('SHOW', 'CIAO', 'ORBITA', 'UNO', 'DUE', 'VIAIBM', 'CHARSET', 'ATTRIB'):
        name, obj = assemble((ROOT/'examples'/f'{stem}.asm').read_text())
        programs[name] = base64.b64encode(obj).decode('ascii')
    cp = json.dumps(bytes(range(256)).decode('cp037')).replace('<', r'\u003c')
    core = (ROOT/'emulator/cpu.js').read_text()
    return f'const CP037={cp};\nconst bundled={json.dumps(programs)};\n{core}'


if __name__ == '__main__':
    page = (ROOT/'emulator/panel.html').read_text()
    save(Path(sys.argv[1]), page.replace('/*CORE*/', bundle()).encode())
