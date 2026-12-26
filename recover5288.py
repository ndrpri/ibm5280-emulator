"""Recover a program and a candidate overlay. Build a separate emulator disk."""
import argparse
import hashlib
import json
from pathlib import Path

from disk5288 import datasets
from floppy import record
from service5288 import INPUT, Module, address, encode_2d, viewer
from storage import save


def recover(raw):
    files = {f['nome']:f for f,_,_ in datasets(raw)}
    area = files['SYSLIST']
    first = area['offset']+area['byte']
    end = area['eoe']*256
    candidates = [i for i in range(first,end,256)
                  if raw[i:i+8]=='EMIVAR  '.encode('cp037') and
                  raw[i+20:i+24]==bytes([0,193,1,21])]
    if len(candidates)!=1:
        raise ValueError('Missing or ambiguous program')
    start = candidates[0]
    stop = start+193*256
    overlay = stop+3*256
    limit = overlay+384*128
    if (limit>end or raw[limit:limit+8]!='GESTINF '.encode('cp037')
            or raw[overlay+80:overlay+87]!='RELEASE'.encode('cp037')):
        raise ValueError('Unexpected boundaries')
    check_directory(raw[overlay:limit])
    return {'EMIVAR':(start,raw[start:stop],256),
            'EMIVARO':(overlay,raw[overlay:limit],128)}


def check_directory(data):
    if len(data)!=384*128:
        raise ValueError('Incomplete overlay')
    sections = []
    for i in range(64):
        j = i//8*128+i%8*10
        key = data[j:j+2].decode('cp037')
        begin = int.from_bytes(data[j+2:j+4],'big')
        end = int.from_bytes(data[j+4:j+6],'big')
        if i>=9:
            if (key,begin,end)!=('  ',385,378):
                raise ValueError('Unexpected directory terminator')
        elif (not key.isdecimal() or not 9<=begin<end<=385 or
              (sections and begin<sections[-1][2])):
            raise ValueError('Invalid overlay boundary')
        else:
            sections.append((key,begin,end))
    if [k for k,_,_ in sections]!='60 62 64 65 70 72 73 81 82'.split():
        raise ValueError('Unexpected overlay sections')
    return sections


def service_menu(backup=False):
    """Offer the surviving accounting files or a host-side image backup."""
    m = Module('COPIA' if backup else 'TOPMAS')
    m.put(0x550,b'\xff')
    m.clear()
    m.text(2,4,'COPIA DEL DISCO 4400' if backup else 'CONSULTAZIONE CONTABILE')
    m.text(2,51,'RICOSTRUZIONE   5288 LAB')
    m.text(3,4,'-'*73)
    if backup:
        m.text(6,5,'USA IL PULSANTE  SALVA COPIA DSK  SOTTO IL VIDEO.')
        m.text(8,5,'VERRANNO COPIATI GLI ARCHIVI CONTABILI E TUTTO IL DISCO,')
        m.text(9,5,'COMPRESI I DATI PRIVATI E LE MODIFICHE IN MEMORIA DI D7.')
        m.text(12,5,'IL NUOVO FILE E\' DESTINATO ALL\'EMULATORE.')
        m.text(14,5,'PER RIAPRIRLO USA  APRI DSK 4400.')
        m.text(18,5,'INVIO PER TORNARE AL MENU INIZIALE')
        m.put(INPUT,'0')
    else:
        m.text(5,5,'ARCHIVI DEL 4400 DISPONIBILI IN ORDINE FISICO')
        m.text(7,8,'1   PRIMA NOTA                  CONTGIOR')
        m.text(9,8,'2   PIANO DEI CONTI             PIACONTI')
        m.text(11,8,'3   PARTITARIO                  PARTITAR')
        m.text(13,8,'0   MENU INIZIALE')
        m.text(16,5,'IL GIORNALE MASTRO E I SALDI NON SONO RICOSTRUITI.')
        m.text(18,5,'FORNIRE CODICE  ==>')
        m.put(INPUT,'1')
    m.label('ask')
    m.enter(18,42 if backup else 26,[11,128])
    if not backup:
        for i,name in enumerate(('INIZIO','LABGIOR','LABPIA','LABPART')):
            m.emit(0x4c,0xf0+i,INPUT)
            m.put(m.const,'  '+('D1' if i else 'D2')+'    '+name.ljust(8))
            m.emit(0x2e,0,m.const)
            m.const+=16
        m.text(20,5,'SCEGLI UNA CIFRA TRA 0 E 3.')
        m.jump('ask')
    else:
        m.put(m.const,'  D2    INIZIO  ')
        m.emit(0x2e,0,m.const)
    return m.finish()


def supplement(objects, *, documents=False):
    """Construct a blank IMD 2D with a basic index for the simulator only."""
    items = {name:(data,length) for name,(_,data,length) in objects.items()}
    items['TOPMAS'] = (service_menu(),256)
    items['COPIA'] = (service_menu(True),256)
    for name,dataset,size in [('GESMOV','MOVICODI',78),('LIST37','MOV37',128),
                              ('LABGIOR','CONTGIOR',145),('LABPIA','PIACONTI',128),
                              ('LABPART','PARTITAR',97)]:
        items[name] = (viewer(name,dataset,size,'',movement=True),256)
    if documents:
        # Empty allocations. The IOBs supply record lengths, not capacity.
        items['DIRLISTF'] = (b'',40)
        items['DIRECTWK'] = (b'',33)
    blocks = {(t,h,r):bytes(1024 if t else 128<<h)
              for t in range(77) for h in range(2) for r in range(1,9 if t else 27)}
    blocks[0,0,5] = record({0:'ERMAP'})
    blocks[0,0,7] = record({0:'VOL1LAB019' if documents else 'VOL1LAB018',71:'M',75:'3',79:'W'})
    for r in range(8,27):
        blocks[0,0,r] = bytes([0xc4])*128
    for r in range(1,27):
        blocks[0,1,r] = bytes([0xc4])*256
    k = 0
    for slot,(name,(data,length)) in enumerate(items.items(),8):
        if (not data and not (documents and name in ('DIRLISTF','DIRECTWK'))) or len(data)%length or slot>26:
            raise ValueError('Bad geometry')
        first = k
        for i in range(0,len(data),1024):
            blocks[k//16+1,k//8%2,k%8+1] = data[i:i+1024].ljust(1024,b'\0')
            k += 1
        end = k
        if not data:
            k += 4 if name=='DIRLISTF' else 1
        if k>=76*16:
            raise ValueError('Disk full')
        blocks[0,0,slot] = record({0:'HDR1',5:name,22:' 1024R',28:address(first),33:'3',
            34:address(k-1),39:'F',43:'I',53:str(length).rjust(4),
            57:str(-len(data)%1024).rjust(5),73:'D',74:address(end),95:'LAB5288',
            122:'D' if documents and name=='DIRLISTF' else ' '})
    return encode_2d(blocks)


if __name__=='__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('source',type=Path)
    parser.add_argument('folder',type=Path)
    parser.add_argument('--documents',action='store_true')
    args = parser.parse_args()
    if args.source.is_symlink() or not args.source.is_file():
        parser.error('Regular source required')
    raw = args.source.read_bytes()
    objects = recover(raw)
    image = supplement(objects,documents=args.documents)
    args.folder.mkdir(mode=0o700)
    out = args.folder/'Recupero_A5'
    out.mkdir(mode=0o700)
    manifest = {'source_sha256':hashlib.sha256(raw).hexdigest(),
                'source_type':'4400 DSK', 'sector_bytes':256, 'objects':{}}
    for name,(offset,data,length) in objects.items():
        save(out/(name+'.bin'),data)
        manifest['objects'][name] = dict(offset_bytes=offset,bytes=len(data),
            first_sector_1=offset//256+1,last_sector_1=(offset+len(data))//256,
            record_bytes=length,records=len(data)//length,
            sha256=hashlib.sha256(data).hexdigest())
    save(out/'manifest.json',(json.dumps(manifest,indent=2)+'\n').encode())
    save(args.folder/('Supplemento_v19.imd' if args.documents else 'Supplemento_v18.imd'),image)
