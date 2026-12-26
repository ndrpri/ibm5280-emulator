"""Build a private, emulator-only service copy of a 2D diskette.

The add-ons use the 5288 instruction subset. They read data sets from D2,
never embed their records, and send output only to the emulated P1.
"""
import argparse
from pathlib import Path
from struct import pack_into

from floppy import partition, record
from storage import decode, labels, save, volume_info

VIEWERS = {'GEST512': ('TRANSITO', 512), 'GESTTUTO': ('TUTORIAL', 40),
           'GEST0314': ('TAB0314', 19), 'GEST0508': ('TAB0508', 15)}
MARKER = b'LAB5288-VIEW-01'
INPUT = 0x560
LINE = 0x1400
DATA = 0x1000


class Module:
    """Small two-pass emitter. Code at 0300, keyboard and IOBs at 0540–07FF."""
    def __init__(self, name):
        self.obj = partition(name)
        self.obj.extend(bytes(3072-len(self.obj)))
        self.pc, self.const = 0x300, 0x800
        self.labels, self.fixups = {}, []
        self.word(20, len(self.obj)//256)
        self.word(22, 0x115)
        self.word(0x124, 0x7c0)
        self.put(0x540, MARKER)
        self.word(0x90, 0x7a0)
        self.obj[0x92] = 128
        self.put(0x7a0, bytes([12, 1, 0, 0]))  # RETEXT
        self.word(0xac, INPUT)
        self.word(0xf9, 0x580)
        self.word(0x580, 0x590)
        self.emit(0xc4)  # KATTCH skips next instruction on attachment
        self.emit(0x2e)

    def put(self, at, value):
        if isinstance(value, str):
            value = value.encode('cp037')
        if at+len(value) > len(self.obj):
            raise ValueError('Module too long')
        self.obj[at:at+len(value)] = value

    def word(self, at, value):
        pack_into('>H', self.obj, at, value)

    def emit(self, op, a=0, arg=0):
        if self.pc >= 0x540:
            raise ValueError('Code too long')
        pack_into('>BBH', self.obj, self.pc, op, a, arg)
        self.pc += 4

    def label(self, name):
        if name in self.labels:
            raise ValueError('Duplicate label')
        self.labels[name] = self.pc

    def jump(self, name, op=0, reg=0):
        self.fixups.append((self.pc, name, False))
        self.emit(op, reg*2)

    def branch(self, op, left, right, name):
        self.fixups.append((self.pc, name, True))
        self.emit(op, left*2, right*512)

    def finish(self):
        for pc, name, relative in self.fixups:
            dst = self.labels[name]
            if relative:
                pack_into('b', self.obj, pc+3, (dst-pc-4)//4)
            else:
                self.word(pc+2, dst)
        return bytes(self.obj)

    def open(self, dsn, name, length):
        i = 0x600 + (dsn-1)*128
        printer = name == 'P1'
        self.put(0x40+4*dsn, bytes([128 if printer else 68, 64 if printer else 128, i>>8, i&255]))
        self.word(i+12, LINE if printer else DATA)
        self.word(i+0x1c, length)
        self.word(i+0x4c, 0x4094 if printer else 0xb050)
        self.put(i+0x60, 'P1' if printer else 'D2')
        if printer:
            self.obj[i+0x13] = 64
        else:
            self.word(i+0x14, self.const)
            self.put(self.const, name.ljust(17))
            self.const += 17
            self.word(i+0x18, 0x1804+(dsn-1)*512)
        self.emit(0x22, 64+dsn, 0xff00)

    def imm(self, reg, value):
        self.emit(0x99, reg*2, value)

    def crt(self, addr, size, row=None, col=None):
        if row is not None:
            self.imm(50, row*256+col)
        self.imm(51, addr)
        self.imm(52, size-1)
        self.emit(0xca, 104, 102*256+101)

    def text(self, row, col, text):
        if col+len(text)>81:
            raise ValueError(text)
        self.put(self.const, text)
        self.crt(self.const, len(text), row, col)
        self.const += len(text)

    def clear(self):
        self.imm(53, 41)
        self.emit(0xc7, 17, 106*256)

    def enter(self, row, col, fields):
        self.put(0x590, bytes([255,15,0xd2,*fields,15,0xe3]))
        self.imm(53, row*256+col)
        self.emit(0xc7, 8, 106*256)
        self.emit(0xcf)
        self.emit(0x36)

    def number(self, addr, reg):
        self.emit(0x83, 2, addr)  # load 4 digits
        self.emit(0xa7, 2, 256+2*reg)

    def digits(self, reg, addr):
        self.emit(0xa6, 2, 256+2*reg)
        self.emit(0x83, 2, 0x8000+addr)

    def copy(self, src, dest, length):
        self.imm(56, dest)
        self.imm(57, src)
        self.emit(0xac, length-1, 112*256+114)


def movement_rows(m, size):
    """Keep long records intact, including blanks and the first physical record."""
    if size==78:
        m.text(5,1,'CD DESCRIZIONE          ALTRI CAMPI DEL RECORD')
        m.imm(54,12)
        m.imm(50,0x0701)
    else:
        m.text(5,4,'N.   RECORD IN DUE RIGHE   /   ORDINE FISICO')
        m.imm(54,6)
        m.imm(50,0x0702)
    m.label('line')
    m.emit(0x20,0xc1,0xff78)
    if size==78:
        m.crt(DATA,2)
        m.emit(0x91,100,3)
        m.crt(DATA+2,20)
        m.emit(0x91,100,21)
        m.crt(DATA+22,56)
        m.emit(0x91,100,256-24)
    else:
        if size==145:
            # A 3A fill byte would switch on a 5281 display attribute.
            # Replace control bytes in the logical display buffer only.
            m.imm(55,DATA)
            m.imm(57,size)
            m.imm(58,64)
            m.label('clean')
            m.emit(0xb8,113,110*256)
            m.branch(0x6f,56,58,'plain')
            m.emit(0xa3,117,110*256)
            m.label('plain')
            m.emit(0x91,110,1)
            m.jump('clean',6,57)
        half = (size+1)//2
        m.emit(0xa6,2,0x178)
        m.crt(0x20c,4)
        m.emit(0x91,100,6)
        m.crt(DATA,half)
        m.emit(0x91,100,256)
        m.crt(DATA+half,size-half)
        m.emit(0x91,100,256-6)
    m.emit(0x91,120,1)
    m.branch(0x6d,60,61,'first')
    m.jump('line',6,54)


def viewer(name, dataset, size, tutorial_title, *, movement=False):
    m = Module(name)
    accounts = movement and name in ('LABGIOR','LABPIA','LABPART')
    m.open(1, dataset, size)
    # IOB +68 holds the last record read, +39 the low word of EOD.
    m.emit(0x98, 122, 0x639)  # BR61 = count
    m.emit(0x93, 122, 1)
    m.imm(60, 1)
    m.label('page')
    m.clear()
    if movement:
        titles = {'MOVICODI':'MOVIMENTI CODIFICATI','MOV37':'INCASSI DA DEFINIRE',
                  'CONTGIOR':'PRIMA NOTA','PIACONTI':'PIANO DEI CONTI','PARTITAR':'PARTITARIO'}
        m.text(2,4,dataset+'  /  '+titles[dataset])
        m.put(0x550,bytes([12 if size==78 else 6]))
    else:
        m.text(2, 4, dataset + '   /   CONSULTAZIONE')
    m.text(2, 51, 'RICOSTRUZIONE   5288 LAB')
    m.text(3, 4, '-'*73)
    m.text(4, 4, 'DISCO 4400     RECORD DI '+str(size)+' BYTE')
    m.text(4, 57, 'TOTALE')
    m.emit(0xa6, 2, 0x17a)
    m.crt(0x20c, 4, 4, 66)
    m.emit(0xa2, 120, 0x554)  # first displayed RRN for panel navigation
    if movement:
        movement_rows(m,size)
    elif size==512:
        m.text(6, 4, 'RECORD')
        m.emit(0xa6, 2, 0x178)
        m.crt(0x20c, 4, 6, 12)
        m.text(6, 23, 'CONTENUTO IN 8 RIGHE DA 64 BYTE')
        m.emit(0x20, 0xc1, 0xff78)
        m.imm(50, 0x0804)
        m.imm(51, DATA)
        m.imm(52, 63)
        m.imm(54, 8)
        m.label('segment')
        m.emit(0xca,104,102*256+101)
        m.emit(0x91,100,256)
        m.emit(0x91,102,64)
        m.jump('segment',6,54)
        m.text(18, 4, 'I RECORD VUOTI CONSERVANO LA POSIZIONE SUL DISCO.')
        m.emit(0x91, 120, 1)
    else:
        if dataset=='TUTORIAL':
            m.text(5, 4, tutorial_title)
        m.text(6, 4, 'RECORD     CONTENUTO ORIGINALE IN EBCDIC')
        m.imm(54, 13)
        m.imm(50, 0x0704)
        m.label('line')
        m.emit(0x20, 0xc1, 0xff78)
        m.emit(0xa6, 2, 0x178)
        m.crt(0x20c, 4)
        m.emit(0x91, 100, 11)
        m.crt(DATA, size)
        m.emit(0x91, 100, 256-11)
        m.emit(0x91, 120, 1)
        m.branch(0x6d, 60, 61, 'first')
        m.jump('line', 6, 54)
    m.branch(0x6f, 61, 60, 'ready')
    m.label('first')
    m.imm(60, 1)
    m.label('ready')
    m.digits(60, INPUT)
    m.text(20, 4, '-'*73)
    m.text(21, 4, 'VAI AL CODICE' if movement and size==78 else 'VAI AL RECORD')
    m.text(21, 27, 'INVIO  AVANTI       0  MENU CONTABILE' if accounts else
           'INVIO PER CONFERMARE IL NUMERO PROPOSTO')
    if movement:
        note = {78:'MODIFICA DESCRIZIONE SU COPIA',
                145:'ARCHIVIO GIORNALIERO   /   MASTRO NON RICOSTRUITO'}
        m.text(23,4,note.get(size,'DATI ORIGINALI IN EBCDIC').ljust(53)+'ESC  MENU')
    else:
        m.text(23, 4, 'SOLA LETTURA                                   ESC  MENU INIZIALE')
    m.label('ask')
    m.enter(21, 20, [0x32,131])
    m.number(INPUT,60)
    m.jump('back' if accounts else 'invalid', 3, 60)
    m.branch(0x6f, 61, 60, 'page')
    m.label('invalid')
    m.text(22, 4, 'NUMERO FUORI INTERVALLO. SCEGLI UN RECORD TRA 1 E IL TOTALE.')
    m.jump('ask')
    if accounts:
        m.label('back')
        m.put(m.const,'  D1    TOPMAS  ')
        m.emit(0x2e,0,m.const)
    return m.finish()


def listing():
    m = Module('STAMPTAB')
    m.open(1, 'TAB0314', 19)
    m.open(2, 'TAB0508', 15)
    m.open(3, 'P1', 64)
    m.put(INPUT,'100010050')
    m.clear()
    m.text(2,4,'STAMPA TABELLE                                 RICOSTRUZIONE   5288 LAB')
    m.text(3,4,'-'*73)
    m.text(5,4,'TABELLA                 DIMENSIONE            RECORD DISPONIBILI')
    for j,(table,length) in enumerate([('TAB0314',19),('TAB0508',15)]):
        m.text(7+j,4,f'{j+1}   {table}            {length} BYTE')
        m.emit(0x98,2*(61+j),0x639+j*128)
        m.emit(0x93,2*(61+j),1)
        m.emit(0xa6,2,0x17a+2*j)
        m.crt(0x20c,4,7+j,50)
    m.text(11,4,'TABELLA            DAL RECORD            AL RECORD')
    m.text(15,4,'TAB PER CAMBIARE CAMPO. INVIO PER PREPARARE IL TABULATO.')
    m.text(16,4,'50 RECORD PER PAGINA. IL PRIMO INTERVALLO PROPONE UNA PAGINA.')
    m.text(19,4,'USCITA P1 / 8000                               ESC  MENU INIZIALE')
    m.label('ask')
    m.enter(12,4,[11,128,15,65,145,0x32,131,15,65,145,0x32,131])
    m.number(INPUT+1,60)
    m.number(INPUT+5,63)
    m.jump('invalid',3,60)
    m.branch(0x6d,60,63,'invalid')
    m.emit(0x4c,0xf1,INPUT)
    m.jump('one')
    m.emit(0x4c,0xf2,INPUT)
    m.jump('two')
    m.label('invalid')
    m.text(21,4,'CONTROLLA LA TABELLA E I LIMITI DEI RECORD.             ')
    m.jump('ask')
    for n,dataset,length in [(1,'TAB0314',19),(2,'TAB0508',15)]:
        m.label('one' if n==1 else 'two')
        m.branch(0x6d,63,60+n,'invalid')
        m.label('header'+str(n))
        heading=('IBM 5288     '+dataset+'     NUMERO E CONTENUTO DEI RECORD').ljust(61)
        m.put(m.const,bytes([12])+heading.encode('cp037')+bytes([21,21]))
        m.copy(m.const,LINE,64)
        m.const+=64
        m.emit(0x30,3,0xff08)
        m.imm(56,LINE)
        m.imm(57,63)
        m.emit(0x3c,112,0xff72)
        m.emit(0x44,21,LINE+63)
        m.imm(54,50)
        m.label('row'+str(n))
        m.emit(0x20,0xc0+n,0xff78)
        m.digits(60,LINE+1)
        m.copy(DATA,LINE+10,length)
        m.emit(0x30,3,0xff08)
        m.emit(0x91,120,1)
        m.branch(0x6d,60,63,'sent')
        m.jump('row'+str(n),6,54)
        m.jump('header'+str(n))
    m.label('sent')
    m.text(21,4,'TABULATO PRONTO. VEDI STAMPANTI PER LA RISTAMPA.       ')
    m.jump('ask')
    return m.finish()


def address(k):
    track, rem = divmod(k, 16)
    return f'{track+1:02}{rem//8}{rem%8+1:02}'


LISTING_MODULES = {'STAANA': 82, 'PRE300': 42}


def build_service(base, recovered, listing_objects=None):
    """Add service objects to an emulator-only duplicate. Never overwrite an HDR1."""
    sectors = decode(base)
    labs = list(labels(sectors))
    info = volume_info(labs)
    if not info or (info['medium'], info['sector_bytes'], info['extra_label_cylinders']) != ('2D',1024,0):
        raise ValueError('Expected standard 2D 1024-byte volume')
    if len(sectors)!=1268 or any(z.kind not in (1,2) or z.c!=z.track or z.h!=z.side for z in sectors):
        raise ValueError('Invalid or remapped media')
    title = 'PROGRAMMA DI GESTIONE DEL TUTORIAL'
    if (recovered[:8]!='GESTTUTO'.encode('cp037') or recovered[22:24]!=bytes([1,21])
            or len(recovered)!=int.from_bytes(recovered[20:22],'big')*256
            or title.encode('cp037') not in recovered):
        raise ValueError('Unexpected recovery sample')
    title_at = recovered.index(title.encode('cp037'))
    heading = recovered[title_at:title_at+len(title)].decode('cp037')
    new = {name: viewer(name, table, size, heading)
           for name,(table,size) in VIEWERS.items()}
    new['STAMPTAB'] = listing()
    k = 74*16
    if listing_objects is not None:
        if listing_objects.keys()!=LISTING_MODULES.keys():
            raise ValueError('Incomplete listing recovery')
        # Leave the five generated modules on cylinder 75. A deleted extent
        # can span the new area, but none of its recorded bytes may be reused.
        for name, pages in LISTING_MODULES.items():
            obj = listing_objects[name]
            if (len(obj)!=pages*256 or obj[:8]!=name.ljust(8).encode('cp037')
                    or obj[20:24]!=bytes([0,pages,1,21])):
                raise ValueError('Unexpected listing object')
            k -= (len(obj)+1023)//1024
        new = {**listing_objects, **new}
    original = {lab[5:22].strip() for _,_,_,lab in labs if lab.startswith('HDR1')}
    if 'PRD100' not in original or original & new.keys():
        raise ValueError('Wrong source floppy or existing module')
    blocks = {(z.track,z.side,z.r):bytearray(z.data) for z in sectors}
    if len(blocks)!=1268:
        raise ValueError('Duplicate sectors')
    free = [(block,off) for key,block in sorted(blocks.items()) if key[:2]==(0,1)
            for off in (0,128) if block[off:off+128]==bytes([0xc4])*128]
    if len(free)<len(new) or any(
            (l.startswith('HDR1') and l[34:39]>=address(k)) or
            (l.startswith('DDR1') and l[34:39]>=address(k) and
             not (l[28:33]<=l[74:79]<=address(k)))
            for _,_,_,l in labs):
        raise ValueError('No free space for service copy')
    if listing_objects is not None:
        # Place recovered labels after the five service labels, even though
        # their extents precede the service programs on the disk.
        n = len(new)-len(listing_objects)
        free = free[n:len(new)]+free[:n]
    for (name, obj),(block,off) in zip(new.items(),free):
        first = k
        for start in range(0,len(obj),1024):
            dst = blocks[k//16+1,(k//8)%2,k%8+1]
            if len(dst)!=1024 or len(set(dst))!=1 or k>=75*16:
                raise ValueError('Non-empty service sector')
            dst[:] = obj[start:start+1024].ljust(1024,b'\0')
            k+=1
        block[off:off+128] = record({0:'HDR1',5:name,22:' 1024R',28:address(first),33:'3',
                                    34:address(k-1),39:'F',43:'I',53:' 256',
                                    57:str(-len(obj)%1024).rjust(5) if len(obj)%1024 else '     ',73:'D',
                                    74:address(k),95:'LAB5288'})
    return encode_2d(blocks)


def encode_2d(blocks):
    out = bytearray(b'IMD 1.18: 25/12/2026 00:00:00\r\n5288 LAB - SERVICE COPY - EMULATOR ONLY\x1a')
    for t in range(77):
        for h in range(2):
            count,code = (8,3) if t else (26,h)
            out.extend((3 if t or h else 0,t,h,count,code))
            out.extend(range(1,count+1))
            for r in range(1,count+1):
                data = blocks[t,h,r]
                if len(data)!=128<<code:
                    raise ValueError('Sector size mismatch')
                if len(set(data))==1:
                    out.extend((2,data[0]))
                else:
                    out.append(1)
                    out.extend(data)
    return bytes(out)


def recovered_tutorial(raw):
    """Locate a residual object by its internal name, not a live file label."""
    sectors = sorted((s for s in decode(raw) if s.track),key=lambda s:(s.track,s.side,s.r))
    if len(sectors)!=1216 or any(s.size!=1024 or s.kind not in (1,2) for s in sectors):
        raise ValueError('Unexpected recovery medium')
    data = b''.join(s.data for s in sectors)
    at = data.index('GESTTUTO'.encode('cp037'))
    if at%1024 or data[at+20:at+24]!=bytes([0,25,1,21]):
        raise ValueError('Unexpected object header')
    return data[at:at+6400]


def recovered_listing(raw):
    """Extract the menu and alphabetical listing from a readable 2D data area."""
    sectors = sorted((s for s in decode(raw) if s.track),key=lambda s:(s.track,s.side,s.r))
    expected = [(t,h,r) for t in range(1,77) for h in range(2) for r in range(1,9)]
    if ([(s.track,s.side,s.r) for s in sectors]!=expected or
            any(s.size!=1024 or s.kind not in (1,2) or s.c!=s.track or s.h!=s.side for s in sectors)):
        raise ValueError('Unexpected recovery medium')
    data = b''.join(s.data for s in sectors)
    objects = {}
    next_sector = None
    for name,pages in LISTING_MODULES.items():
        key = name.ljust(8).encode('cp037')
        starts = [i for i in range(0,len(data),1024)
                  if data[i:i+8]==key and data[i+20:i+24]==bytes([0,pages,1,21])]
        if (len(starts)!=1 or starts[0]+pages*256>len(data)
                or next_sector is not None and next_sector!=starts[0]):
            raise ValueError('Missing, ambiguous or truncated listing object')
        objects[name] = data[starts[0]:starts[0]+pages*256]
        next_sector = starts[0]+((pages+3)//4)*1024
    return objects


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('source',type=Path)
    parser.add_argument('residual',type=Path)
    parser.add_argument('destination',type=Path)
    parser.add_argument('--recover-listing',action='store_true')
    args = parser.parse_args()
    if any(not p.is_file() or p.is_symlink() for p in (args.source,args.residual)):
        parser.error('Regular source files required')
    raw = args.residual.read_bytes()
    sample = recovered_tutorial(raw)
    obj = recovered_listing(raw) if args.recover_listing else None
    save(args.destination,build_service(args.source.read_bytes(),sample,obj))
