// Laboratory foreground partition only. GA21-9353-1 pp. 162, 168, 222, 350.
const hex = (n, width=4) => n.toString(16).toUpperCase().padStart(width,'0');
const decodeText = bytes => Array.from(bytes, b => CP037[b]).join('');
function check(condition, message) {
  if (!condition) throw Error(message);
}

// Approximate glyphs from the laboratory 5281. The source byte is retained.
const nativeGlyphs = Array.from(CP037);
for (const [k,v] of Object.entries({
  0x4a:'[',0x4f:'!',0x5a:']',0x5f:'^',0x6a:'¦',0x8c:'ā',0x8d:'≤',0x8e:'ₐ',
  0xac:'Ð',0xad:'↑',0xae:'Þ',0xb0:'¢',0xb3:'₧',0xba:'¬',0xbb:'|',0xbc:'≠',
  0xca:'-',0xda:'≥',0xe1:' ',0xff:' '
})) nativeGlyphs[k]=v;

function glyph(byte,native) {
  if(byte===31) return '█';
  if(native && byte>=16 && byte<=25) return String(byte-16);
  if(native && byte===28) return '#';
  if(native && byte===30) return '¯';
  if(byte<64) return ' ';
  const ch=(native?nativeGlyphs:CP037)[byte];
  return ch.charCodeAt(0)===159?' ':ch;
}

// Read the page-zero image and the foreground IOB from the exported pair.
// GA21-9353-1 pp. 36, 61–63. This narrow profile does not perform IPL.
function foregroundProfile(ipl, parts) {
  check(ipl.length>=65536 && ipl.length%256===0 && parts.length>=256 &&
        parts.length%256===0 && decodeText(parts.subarray(0,8))==='SYSIPL  ',
        'Servono le due copie BIN di SYSIPL e PARTS.');
  const high=ipl[2], page=ipl[3], size=(parts[8]+1)*256;
  check((ipl[1]&128) && high!==255 && page<16 && parts[0x23]===0 &&
        (parts[0x13]&15)===page && (parts[0x14]&15)===page &&
        high*256+size<=65536 && size>=1536 && parts[22]===1 && parts[23]===21,
        'Configurazione foreground 0 assente o incoerente.');
  let end=65536;
  for(let offset=0;offset<32;offset+=4)
    if(ipl[offset+2]!==255 && ipl[offset+3]===0) end=Math.min(end,ipl[offset+2]*256);
  check(end>=0x200 && (parts[0x12]>>4)===0 &&
        ipl[0x140]===0 && ipl[0x141]===0 && (ipl[0x142]*256+ipl[0x143])<end &&
        (ipl[0x142]*256+ipl[0x143])>=0x100, 'Area comune 1 non riconosciuta.');
  check(parts[0xda]===24 && parts[0xdb]===80,'Serve una configurazione 5281 da 24 × 80.');
  return {common:Uint8Array.from(ipl.subarray(0,end)),base:page*65536+high*256,
          size,number:0,refresh:parts[0xd8]*256+parts[0xd9]};
}

// Flat 306 × 4 × 32 × 256 image, basic index. Sector numbers begin at 1.
// Read just the index at mount. File.slice supplies data only on demand.
async function mount4400(file) {
  check(file.size===10027008,'Dimensione DSK inattesa per il 4400.');
  const index=new Uint8Array(await file.slice(0,32768).arrayBuffer());
  check(index.length===32768 && decodeText(index.subarray(768,772))==='VOL1','VOL1 assente.');
  check(index[778]===64,'Volume protetto non supportato.');
  const entries=new Map();
  let prev=128;
  for(let offset=896;offset<index.length;offset+=128){
    const label=index.slice(offset,offset+128),s=decodeText(label);
    if(s==='D'+' '.repeat(127))continue;
    const name=s.slice(5,22).trimEnd();
    check(s.startsWith('HDR1') && /^[A-Z0-9_]{1,17}$/.test(name) && !entries.has(name) &&
          s.slice(22,28).trim()==='256R' && s[33]==='1' && ' F'.includes(s[39]) &&
          s[41]===' ' && s[44]===' ' && s[73]==='D','HDR1 non gestita alla posizione '+(offset/128+1));
    const number=(start,n,empty=0)=>{
      const value=s.slice(start,start+n).trim();
      check(/^[0-9]*$/.test(value),'Numero HDR1 non valido.');
      return value?Number(value):empty;
    };
    const first=number(28,5),last=number(34,5),end=number(74,5);
    const length=number(53,4,256),back=number(57,5),size=(end-first)*256-back;
    check(prev<first && first<=last && last<38913 && end<=last+1 && back<256 &&
          size>=0 && length>0 && size%length===0,'Estensione HDR1 non valida per '+name);
    prev=last;
    entries.set(name,{name,label,position:offset/128+1,first,last,length,size});
  }
  check(entries.size,'Indice 4400 vuoto.');
  const history=[];
  const disk={entries,reads:0,log:[],last:'Indice 4400 · settori 1–128',
    get image(){return file;},
    get changes(){return history.length;},
    get lastEdit(){return history.at(-1)?.labels?'claims':history.length?'movement':'';},
    // Publish a completed transaction only on the emulator's working copy.
    // The source is always retained for undo, including the old index labels.
    applyClaims(result){
      check(result.base===file && result.image.size===file.size,'La copia 4400 è cambiata.');
      const labels=new Map();
      for(const [name,e] of result.labels)labels.set(name,entries.get(name));
      history.push({base:file,labels});
      for(const [name,e] of result.labels)entries.set(name,e);
      file=result.image;
    },
    undoClaims(){
      check(this.lastEdit==='claims','Nessuna operazione E4 da annullare.');
      const {base,labels}=history.pop();
      file=base;
      for(const [name,e] of labels)entries.set(name,e);
    },
    // The operator can edit a 20-byte description on a fork of the image.
    // The CPU has no WRT path to this operation or to the source file.
    async describeMovement(code){
      const e=entries.get('MOVICODI');
      check(e?.length===78 && e.size===99*78 && Number.isInteger(code) && code>=1 && code<=99,
            'Serve un codice movimento da 01 a 99 sul tracciato da 78 byte.');
      const row=await this.read(e.name,(code-1)*78,78);
      check(decodeText(row.slice(0,2))===String(code).padStart(2,'0'),'Codice e posizione diversi.');
      const value=decodeText(row.slice(2,22));
      check(/^[A-Z0-9 .,'()+/\-]+$/.test(value) && /[A-Z]/.test(value),
            'Codice senza descrizione riconosciuta. Modifica disattivata.');
      return value.trimEnd();
    },
    async editMovement(code,value){
      const base=file,old=await this.describeMovement(code);
      check(base===file,'Copia cambiata durante la lettura.');
      check(typeof value==='string' && /^[A-Z0-9 .,'()+/\-]{1,20}$/.test(value) && /[A-Z]/.test(value),
            'Usa fino a 20 caratteri con almeno una lettera da A a Z.');
      check(old!==value.trimEnd(),'La descrizione è già uguale.');
      const at=(entries.get('MOVICODI').first-1)*256+(code-1)*78+2;
      const field=Uint8Array.from(value.padEnd(20),c=>CP037.indexOf(c));
      const copy=new Blob([base.slice(0,at),field,base.slice(at+20)]);
      check(copy.size===base.size,'Dimensione della copia non valida.');
      history.push({base,code});
      file=copy;
    },
    undoMovement(){
      check(this.lastEdit==='movement','Nessuna modifica movimento da annullare.');
      const change=history.pop();
      file=change.base;
      return change.code;
    },
    async read(name,offset=0,n){
      const entry=entries.get(name);
      check(entry,'Archivio assente sul 4400 · '+name);
      if(n===undefined)n=entry.size-offset;
      check(Number.isSafeInteger(offset) && Number.isSafeInteger(n) && offset>=0 && n>0 &&
            offset+n<=entry.size,'Lettura fuori archivio · '+name);
      const start=(entry.first-1)*256+offset;
      const bytes=new Uint8Array(await file.slice(start,start+n).arrayBuffer());
      check(bytes.length===n,'Lettura DSK incompleta.');
      disk.reads++;
      disk.last='4400 · '+name+' · settori '+(1+Math.floor(start/256))+'–'+Math.ceil((start+n)/256);
      disk.log.push(disk.last);
      if(disk.log.length>60)disk.log.shift();
      return bytes;
    }};
  return disk;
}

// Diskette 2D, 1024-byte sectors, direct C/H/R mapping. Keep offsets into the IMD
// instead of extracting binaries. Both halves of side 1 labels are valid.
async function mount4000(file) {
  check(file.size>0 && file.size<=2*1024*1024,'Dimensione IMD non valida.');
  const raw=new Uint8Array(await file.arrayBuffer());
  let p=raw.indexOf(26)+1;
  check(p && String.fromCharCode(...raw.slice(0,3))==='IMD','Intestazione IMD assente.');
  const sectors=new Map(),index=[],slots=[];
  while(p<raw.length){
    const [mode,tr,h,count,code]=raw.subarray(p,p+5);
    p+=5;
    check(tr<77 && h<=1 && mode===(!tr&&!h?0:3) && count===(tr?8:26) &&
          code===(tr?3:h),'Serve un IMD 2D da 1024 byte senza rimappatura.');
    const ids=raw.subarray(p,p+count),size=128<<code;
    check(ids.length===count,'Traccia IMD incompleta.');
    p+=count;
    for(const id of ids){
      const kind=raw[p++],key=tr?(tr-1)*16+8*h+id:-32*h-id;
      check(id>=1 && id<=count && !sectors.has(key) && (kind===1 || kind===2),
            'Settore 2D duplicato, assente o danneggiato.');
      const n=kind===1?size:1;
      check(p+n<=raw.length,'Settore 2D incompleto.');
      sectors.set(key,{offset:p,n});
      if(!tr && (h || id>=7)){
        const block=n===1?new Uint8Array(size).fill(raw[p]):raw.slice(p,p+n);
        for(let j=0;j<size;j+=128){
          const position=h?27+2*(id-1)+j/128:id;
          index[position]=block.slice(j,j+128);
          slots[position]={key,at:j};
        }
      }
      p+=n;
    }
  }
  const vol=decodeText(index[7]||[]);
  check(sectors.size===1268 && vol.startsWith('VOL1') && vol[71]==='M' &&
        vol[75]==='3' && vol[64]===' ','Volume 2D incompleto o non supportato.');
  const entries=new Map(),used=new Set();
  for(let position=8;position<index.length;position++){
    const label=index[position],s=decodeText(label);
    if(!s.startsWith('HDR1'))continue;
    const name=s.slice(5,22).trimEnd();
    const address=i=>{
      const a=s.slice(i,i+5),t=Number(a.slice(0,2));
      check(/^\d\d[01]0[1-8]$/.test(a) && t>0 && t<=76,'Indirizzo 2D non valido.');
      return (t-1)*16+Number(a[2])*8+Number(a[4]);
    };
    const first=address(28),last=address(34),end=address(74);
    const length=Number(s.slice(53,57)),back=Number(s.slice(57,62)),size=(end-first)*1024-back;
    const labText=vol.startsWith('VOL1LAB019') && s.slice(95,102)==='LABTEXT';
    check((/^[A-Z0-9_]{1,17}$/.test(name) || (labText && /^[A-Z0-9][A-Z0-9 ]{0,16}$/.test(name))) &&
          !entries.has(name) &&
          s.slice(22,28).trim()==='1024R' && s[33]==='3' && s[73]==='D' &&
          first<=last && first<=end && end<=last+1 && size>=0 && length>0 && Number.isInteger(back) &&
          back>=0 && back<1024 && size%length===0,'Etichetta 2D non supportata.');
    for(let k=first;k<=last;k++){
      check(!used.has(k),'Archivi 2D sovrapposti.');
      used.add(k);
    }
    entries.set(name,{name,label,position,first,last,length,size,labText});
  }
  check(entries.size,'Nessun archivio 2D trovato.');
  // Keep compressed sectors and their original order intact until edited.
  // Rebuild only the affected IMD blocks, including the HDR1 half-sector.
  let patches=new Map();
  const history=[];
  function block(key){
    if(patches.has(key))return patches.get(key);
    const {offset,n}=sectors.get(key);
    return n===1?new Uint8Array(key>0?1024:key<-32?256:128).fill(raw[offset]):
      raw.subarray(offset,offset+n);
  }
  function address(first){
    const k=first-1;
    check(k>=0 && k<1216,'Indirizzo oltre il floppy.');
    return String(1+(k>>4)).padStart(2,'0')+((k>>3)&1)+'0'+(k%8+1);
  }
  const encode=s=>Uint8Array.from(s,x=>CP037.indexOf(x));
  // Only allocate on our own supplement. Blank directory slots are D-filled.
  // Leave one sector addressable beyond the allocation for the end pointer.
  function planDocument(name,length,limit){
    const template=entries.get('DIRECTWK');
    check(vol.startsWith('VOL1LAB019') && template?.length===33 &&
          entries.get('DIRLISTF')?.length===40,'Collega il supplemento documenti al 4000.');
    check(/^[A-Z0-9][A-Z0-9 ]{0,16}$/.test(name) && name===name.trimEnd(),
          'Scegli un nome di 1–17 lettere o cifre, con eventuali spazi interni.');
    check(!entries.has(name) && !catalogEntry(drive,name),'Nome già presente sul 4000. Scegline un altro.');
    check(Number.isInteger(length) && length>=1 && length<=256,'Lunghezza riga da 1 a 256.');
    let first=1,position=8;
    for(const entry of entries.values()){
      check(entry.labText || decodeText(entry.label.subarray(95,102))==='LAB5288',
            'Volume estraneo al laboratorio.');
      first=Math.max(first,entry.last+1);
      position=Math.max(position,entry.position+1);
    }
    check(index[position]?.every(b=>b===0xc4),'Nessuna etichetta libera per il documento.');
    const capacity=Math.min(64000,Math.floor((1216-first)*1024/length));
    if(limit===0)limit=capacity;
    check(Number.isInteger(limit) && limit>0 && limit<=capacity,
          'Righe disponibili sul 4000 con questa lunghezza · '+capacity+'.');
    const last=first+Math.ceil(limit*length/1024)-1,label=template.label.slice();
    label.set(encode(name.padEnd(17)),5);
    label.set(encode(address(first)),28);label.set(encode(address(last)),34);
    label.set(encode(String(length).padStart(4)),53);
    label.set(encode('LABTEXT'),95);
    return {name,label,position,first,last,length,limit,labText:true,size:0};
  }
  // Stage all affected sectors before publishing either the text or its index.
  function stage(updated,e,data){
    check(e && e.label[43]===CP037.indexOf('I') && data instanceof Uint8Array &&
          data.length%e.length===0,'Formato di scrittura 4000 non supportato.');
    check(data.length<=(e.last-e.first+1)*1024,'Spazio esaurito sul floppy per '+e.name+'.');
    const label=e.label.slice(),end=e.first+Math.ceil(data.length/1024);
    label.set(encode(address(end)),74);
    label.set(encode(String((1024-data.length%1024)%1024).padStart(5)),57);
    const {key,at}=slots[e.position],header=(updated.get(key)||block(key)).slice();
    header.set(label,at);updated.set(key,header);
    for(let j=0;j<data.length;j+=1024){
      const k=e.first+j/1024,part=block(k).slice();
      part.set(data.subarray(j,j+1024));updated.set(k,part);
    }
    return label;
  }
  const drive={entries,planDocument,reads:0,last:'4000 · indice 2D',log:[],
    get changes(){return history.length;},
    get image(){
      if(!patches.size)return file;
      const parts=[];
      let start=0;
      for(const [key,{offset,n}] of sectors){
        if(!patches.has(key))continue;
        parts.push(raw.subarray(start,offset-1),Uint8Array.of(1),patches.get(key));
        start=offset+n;
      }
      return new Blob([...parts,raw.subarray(start)]);
    },
    records(name){
      const e=entries.get(name);
      check(e,'Archivio 4000 assente.');
      const data=new Uint8Array(e.size);
      for(let j=0;j<e.size;j+=1024)data.set(block(e.first+j/1024).subarray(0,e.size-j),j);
      return data;
    },
    writeRecords(name,data,documentData=null){
      const e=entries.get(name),updated=new Map(patches),label=stage(updated,e,data);
      let added;
      if(documentData){
        const {title,width,limit,bytes}=documentData;
        check(name==='DIRLISTF' && bytes.length<=limit*width,'Documento fuori limite.');
        added=planDocument(title,width,limit);
        added.label=stage(updated,added,bytes);
        added.size=bytes.length;
        entries.set(title,added);
      }
      history.push({patches,e,label:e.label,size:e.size,added});
      patches=updated;e.label=label;e.size=data.length;
      this.last='4000 · scrittura su copia · '+name;
      this.log.push(this.last);
    },
    undo(){
      check(history.length,'Nessuna modifica sul floppy.');
      const prev=history.pop();
      if(prev.added)entries.delete(prev.added.name);
      patches=prev.patches;prev.e.label=prev.label;prev.e.size=prev.size;
      this.last='4000 · modifica annullata · '+prev.e.name;
    },
    deleted(e,number){
      const marker=e.label[122],offset=number*e.length-1;
      return number>0 && offset<e.size && e.label[43]===CP037.indexOf('I') && marker!==64 &&
        marker!==0 && block(e.first+Math.floor(offset/1024))[offset%1024]===marker;
    },
    async read(name,offset=0,n){
    const entry=entries.get(name);
    check(entry,'Archivio assente sul 4000 · '+name);
    if(n===undefined)n=entry.size-offset;
    check(Number.isSafeInteger(offset) && offset>=0 && Number.isSafeInteger(n) &&
          n>0 && offset+n<=entry.size,'Lettura fuori archivio · '+name);
    const out=new Uint8Array(n);
    for(let j=0;j<n;){
      const at=offset+j,start=at%1024,len=Math.min(n-j,1024-start);
      const key=entry.first+Math.floor(at/1024),sector=sectors.get(key);
      if(patches.has(key)){out.set(block(key).subarray(start,start+len),j);j+=len;continue;}
      const pos=sector.offset+(sector.n===1?0:start);
      const part=new Uint8Array(await file.slice(pos,pos+(sector.n===1?1:len)).arrayBuffer());
      check(part.length===(sector.n===1?1:len),'Lettura 2D incompleta.');
      if(sector.n===1)out.fill(part[0],j,j+len);
      else out.set(part,j);
      j+=len;
    }
    this.reads++;
    this.last='4000 · '+name+' · '+n+' byte';
    this.log.push(this.last);
    if(this.log.length>60)this.log.shift();
    return out;
  }};
  return drive;
}

// Assemble a separate 4400 image only at recognized completion points.
// Fixed records keep their extents. Only index HDR1 end pointers may move.
function claimResult(task){
  const {disk,claims,overlay,claimIndexes,request,form}=task;
  const batch=claims===4 || claims===9;
  check(!task.pending && task.stop && task.ramWrites && (
    (claims===1 && form?.index===8 && overlay.has('SINGIOR')) ||
    (claims===3 && form?.index===5 && overlay.has('SINGIOR')) ||
    (batch && request?.name===(claims===4?'GESINI':'INIZIO') &&
     claimIndexes.size===5 && overlay.has('STORSIN'))),'Operazione E4 incompleta.');
  const base=disk.image,patches=[],labels=new Map();
  for(const [name,rows] of overlay){
    const e=disk.entries.get(name);
    check(['SINGIOR','STORSIN','REPSIN','PORTAFRC'].includes(name) && e,'Archivio E4 inatteso.');
    for(const [n,row] of rows){
      check(Number.isInteger(n) && n>=1 && n*e.length<=e.size && row.length===e.length,
            'Record E4 fuori archivio.');
      patches.push([(e.first-1)*256+(n-1)*e.length,row]);
    }
  }
  const counts=[];
  if(batch)for(const [name,index] of claimIndexes){
    const e=disk.entries.get(name),{data,size}=index,len=e.length;
    check(index.loaded && /^INDSIN(PO|SI|IT|DA|TA)$/.test(name) && size%len===0 &&
          size<=data.length && size<=(e.last-e.first+1)*256,'Dimensioni indice E4 non valide.');
    const st=disk.entries.get('STORSIN');
    let previous='';
    for(let i=0;i<size;i+=len){
      const key=String.fromCharCode(...data.subarray(i,i+len));
      const ref=decodeText(data.subarray(i+len-4,i+len));
      check(key>=previous && /^\d{4}$/.test(ref) && Number(ref)>1 && Number(ref)*st.length<=st.size,
            'Ordine o riferimento non valido · '+name);
      previous=key;
    }
    const label=e.label.slice(),end=e.first+Math.ceil(size/256);
    label.set(Uint8Array.from(String(end).padStart(5,'0'),x=>CP037.indexOf(x)),74);
    label.set(Uint8Array.from(String((256-size%256)%256).padStart(5),x=>CP037.indexOf(x)),57);
    patches.push([(e.position-1)*128,label],[(e.first-1)*256,data.slice(0,size)]);
    labels.set(name,{...e,label,size});
    counts.push(name+' '+e.size/len+' → '+size/len);
  }
  let start=0;
  const parts=[];
  for(const [pos,bytes] of patches.sort((a,b)=>a[0]-b[0])){
    check(pos>=start && pos+bytes.length<=base.size,'Sovrapposizione di archivi E4.');
    parts.push(base.slice(start,pos),bytes);start=pos+bytes.length;
  }
  const image=new Blob([...parts,base.slice(start)]);
  const summary=claims===4?'Trasferimento allo storico':claims===9?'Riorganizzazione dello storico':'Giornaliero';
  return {base,image,labels,summary,counts};
}

function catalogEntry(drive,title){
  const e=drive.entries.get('DIRLISTF');
  check(e?.length===40,'Collega il supplemento documenti al 4000.');
  const data=drive.records(e.name);
  for(let j=0;j<data.length;j+=40){
    if(!drive.deleted(e,j/40+1) && decodeText(data.subarray(j,j+17)).trimEnd()===title)
      return decodeText(data.subarray(j,j+40));
  }
}

function documentBytes(text,width,limit){
  const rows=text.replace(/\r\n?/g,'\n').split('\n');
  check(text.trim(),'Scrivi il testo del documento.');
  check(rows.length<=limit,'Superato il limite di '+limit+' righe.');
  const data=new Uint8Array(rows.length*width).fill(64);
  for(const [i,row] of rows.entries()){
    check(row.length<=width,'Riga '+(i+1)+' oltre le '+width+' colonne. Vai a capo con Invio.');
    for(let j=0;j<row.length;j++){
      const byte=CP037.indexOf(row[j]);
      check(byte>=64 && byte!==255,'Carattere non rappresentabile in EBCDIC alla riga '+(i+1)+', colonna '+(j+1)+'.');
      data[i*width+j]=byte;
    }
  }
  return data;
}

function readDocument(drive,title){
  const e=drive.entries.get(title);
  check(e?.labText,'Testo assente sul 4000. Verifica il nome o consulta la lista con E6 → 4.');
  const rows=[],data=drive.records(title);
  for(let i=0;i<data.length;i+=e.length)rows.push(decodeText(data.subarray(i,i+e.length)).replace(/ +$/,''));
  return rows.join('\n');
}

// Simulate the editor's one-record work file on a private staging disk.
// DIRUPDAT itself performs the indexed search, date conversion and write.
// Publish only its completed catalog and retain the prior IMD for undo.
async function updateDocumentCatalog(system,title,unit,limit,lines,documentData=null){
  const drive=system.disk.floppy,entry=drive.entries.get('DIRLISTF');
  check(entry?.length===40 && drive.entries.get('DIRECTWK')?.length===33,
        'Il floppy deve contenere DIRLISTF e DIRECTWK.');
  check(/^[A-Z0-9][A-Z0-9 ]{0,16}$/.test(title) && ['4000','4400'].includes(unit),
        'Nome o unità non validi.');
  check(Number.isInteger(limit) && Number.isInteger(lines) && limit>0 && limit<=65535 &&
        lines>=0 && lines<=limit,'Controlla il numero di righe e il limite.');
  if(documentData){
    check(unit==='4000' && documentData.bytes.length===lines*documentData.width,'Dimensioni incoerenti.');
    drive.planDocument(title,documentData.width,limit);
  }else if(drive.entries.get(title)?.labText){
    const e=drive.entries.get(title);
    check(unit==='4000' && lines===e.size/e.length && limit*e.length<=(e.last-e.first+1)*1024,
          'I dati del catalogo devono corrispondere al testo sul 4000.');
  }
  const change=drive.changes,copy=await mount4000(drive.image);
  const work=new Uint8Array(33),w=new DataView(work.buffer);
  work.set(Uint8Array.from(title.padEnd(17)+unit,x=>CP037.indexOf(x)));
  w.setUint32(22,limit);w.setUint32(29,lines);
  copy.writeRecords('DIRECTWK',work);
  const disk=Object.create(system.disk);
  disk.floppy=copy;
  const program=await system.disk.read('DIRUPDAT');
  const task=new CPU5288(program,true,{...system,disk});
  for(let n=0;n<150000 && !task.stop;n++){
    task.step();
    if(task.pending)await task.finishRead();
  }
  check(task.request?.name==='DOCMENU' && copy.changes===2 &&
        drive===system.disk.floppy && drive.changes===change,'Aggiornamento incompleto. Catalogo invariato.');
  const data=copy.records('DIRLISTF');
  const expected=title.padEnd(17)+unit+String(limit).padStart(5,'0')+String(lines).padStart(5,'0');
  let valid=false;
  for(let j=0;j<data.length;j+=40){
    if(decodeText(data.subarray(j,j+31))===expected && !copy.deleted(copy.entries.get('DIRLISTF'),j/40+1))valid=true;
  }
  check(valid,'Verifica del nuovo record non riuscita. Catalogo invariato.');
  drive.writeRecords('DIRLISTF',data,documentData && {...documentData,title,limit});
}

// Date in the system control block, GA21-9353-1 p. 40.
function setSystemDate(profile,value) {
  const ms=Date.parse(value+'T00:00:00Z');
  check(Number.isFinite(ms) && new Date(ms).toISOString().slice(0,10)===value,
        'Scegli una data di sistema valida.');
  const date=new Date(ms),year=date.getUTCFullYear();
  check(year>=1900 && year<=2155,'Anno fuori intervallo.');
  const day=1+(ms-Date.UTC(year,0,1))/86400000;
  profile.common.set([year-1900,day>>8,day&255,date.getUTCMonth()+1,date.getUTCDate()],0xc0);
  profile.date=value;
}

const decimalAddress = x => ((x&15)<<8) | (x&240);
// GA21-9353-1 p. 286. In double-register mode bit 11 extends the count.
const shiftWidth = a => a&0x20 ? 32 : a&0x10 ? 16 : 8;
const shiftCount = a => (a & (a&0x20 ? 0x1f : 0x0f))+1;
const immediateOps = {0x91:'+',0x93:'-',0x9b:'&',0x9d:'|',0x9f:'^'};
// GA21-9353-1, pp. 399 ff. SCS subset for line printers.
// A WRT only appends to this local spool. No host print side effect.
class Printer5288 {
  constructor(address){
    this.address=address;
    this.pages=[];
    this.row=0;this.col=0;this.height=66;this.width=132;this.records=0;
    this.newPage=true;
  }
  write(bytes){
    let idx=0;
    const take=()=>{check(idx<bytes.length,'Controllo SCS incompleto.');return bytes[idx++];};
    while(idx<bytes.length){
      const ch=take();
      if(ch>=64){
        if(this.col===this.width){this.col=0;this.row++;}
        if(this.row>=this.height){this.newPage=true;this.row=0;}
        if(this.newPage){
          check(this.pages.length<250,'Coda piena · 250 pagine.');
          this.pages.push([]);this.newPage=false;
        }
        const lines=this.pages.at(-1),line=lines[this.row]||'';
        const glyph=ch===255?' ':CP037[ch];
        lines[this.row]=line.slice(0,this.col).padEnd(this.col,' ')+glyph+line.slice(this.col+1);
        this.col++;
      }else if(ch===0)continue;
      else if(ch===0x0d)this.col=0;
      else if(ch===0x0c){this.row=this.col=0;this.newPage=true;}
      else if(ch===0x15 || ch===0x1e){this.row++;this.col=0;}
      else if(ch===0x25)this.row++;
      else if(ch===0x34){
        const cmd=take(),n=take();
        if(cmd===0x4c)this.row+=n;
        else if(cmd===0xc4 && n){if(n-1<this.row)this.newPage=true;this.row=n-1;}
        else if(cmd===0xc0 && n)this.col=n-1;
        else if(cmd===0xc8)this.col+=n;
        else throw Error('Posizione SCS non gestita · '+hex(cmd,2));
        check(this.col<=this.width,'Colonna SCS fuori pagina.');
      }else if(ch===0x2b){
        const cmd=take(),len=take();
        if(cmd===0xc8 && len===3){take();take();} // Graphic error action
        else if((cmd===0xc2 || cmd===0xc1) && len===2){
          const n=take();
          if(cmd===0xc2)this.height=n||66;
          else this.width=n||132;
          check(this.height<=66 && this.width<=132,'Formato stampante non supportato.');
        }else throw Error('Formato SCS non gestito · '+hex(cmd,2));
      }else throw Error('Controllo SCS non gestito · '+hex(ch,2));
    }
    this.records++;
  }
}

class CPU5288 {
  constructor(obj, diagnostic=false, profile=null, device='4400') {
    check(obj.length>=1280 && obj.length<=65536 && obj.length===256*(obj[20]*256+obj[21]),
          'Lunghezza incompatibile con la partizione.');
    // The two text editors start in the first record buffer. They overwrite
    // that initialization code with blanks once execution has moved past it.
    const module=decodeText(obj.subarray(0,8));
    const editorEntry=module==='SYSEDIT1'?0x2500:module==='SYSEDIT2'?0x2480:0;
    this.editor=diagnostic && !!profile?.disk && device==='4400' && !!editorEntry &&
      obj[16]===2 && obj[17]===0x34 && obj[22]*256+obj[23]===editorEntry &&
      obj.length===(module==='SYSEDIT1'?0x4600:0x4500) ? module : null;
    this.firstInstruction=this.editor?0x234:0x300;
    check(diagnostic ? this.editor || (obj[22]===1 && obj[23]===21) : obj.length===1280,
          'Formato della partizione non riconosciuto.');
    this.common=null;
    this.inCommon=false;
    this.base=0;
    this.programLength=obj.length;
    this.lastAccess='';
    if(profile) {
      check(diagnostic && obj.length<=profile.size,'Modulo troppo grande per la partizione.');
      this.base=profile.base;
      this.common=Uint8Array.from(profile.common);
      this.memory=new Uint8Array(profile.size);
      this.memory.set(obj);
      this.memory[8]=profile.size/256-1;
      this.memory[0x0d]=(this.base>>8)&255;
      this.memory[0x13]=0x80 | (this.base>>16);
      this.memory[0x14]=(obj[0x14]&240) | (this.base>>16);
      this.memory[0x23]=profile.number;
      this.memory[0xd8]=profile.refresh>>8;
      this.memory[0xd9]=profile.refresh&255;
      this.memory[0xda]=24;
      this.memory[0xdb]=80;
    } else this.memory = Uint8Array.from(obj);
    this.words = new DataView(this.memory.buffer, this.memory.byteOffset, this.memory.length);
    this.pc = this.words.getUint16(16);
    check(this.pc>=this.firstInstruction && this.pc%4===0 && this.pc+4<=obj.length &&
          (diagnostic || this.pc===0x300), 'Ingresso non valido.');
    this.video = new Uint8Array(1920).fill(64);
    this.native = new Uint8Array(1920);
    this.statusLine=new Uint8Array(80).fill(64);
    this.statusNative=new Uint8Array(80);
    this.showStatus=false;
    this.attached=false;
    this.screenPosition=0x0201;
    this.form=null;
    this.pauseDetails=false;
    this.numericWarning='';
    this.keyboardReturn=null;
    this.forwardExit=null;
    this.accept=null;
    this.lastInput='';
    this.request=null;
    this.disk=profile?.disk;
    this.files=new Map();
    this.printers=new Map();
    // Per-program scratch space. Neither WRT nor WRTI changes disk.image.
    this.printUpdates=device==='4000';
    this.moduleName=module.trim();
    // Only the recovered listing with this exact record layout uses the bridge.
    this.legacyList=this.printUpdates && this.moduleName==='STAANA' &&
      obj.length===20992 && this.words.getUint32(0xfa8)===0x99a20909 &&
      this.words.getUint32(0xf94)===0x99a208ee && this.words.getUint32(0x101c)===0x99a208eb;
    this.claims=this.printUpdates && /^SINAG[1234679]  $/.test(module)?Number(module[5]):0;
    // Six STAPIA work totals are shipped filled with 3A. Initialize only
    // this object's untouched work area, never a decimal field on disk.
    if(this.printUpdates && this.moduleName==='STAPIA' && obj.length===34560 &&
       this.words.getUint32(0x3450)===0x8af119c6 && this.words.getUint32(0x34a8)===0x8b0299f2 &&
       this.memory.subarray(0x19c6,0x1a0a).every(x=>x===0x3a)){
      this.memory.fill(0xf0,0x19c6,0x1a0a);
      this.numericWarning='Totalizzatori temporanei del piano dei conti inizializzati a zero.';
    }
    this.claimIndexes=new Map();
    this.overlay=new Map();
    this.ramWrites=0;
    this.lastClose=null;
    this.pending=null;
    if(this.disk){
      this.memory[0x34]=device==='4000'?0x40:0x44;
      this.words.setUint16(0x132,0x4400);
    }
    this.count = 0;
    this.writes = 0;
    this.stop = '';
    this.last = '';
  }
  // A single, in-memory checkpoint at a stopped ENTR. Keep the read-only
  // disk handle and its access log live, but copy all mutable CPU buffers.
  copyAtForm() {
    check(this.disk && this.form && this.stop && !this.pending && this.keyboardReturn===null,
          'Ripristino disponibile solo a modulo fermo.');
    const {disk,...state}=this;
    const copy=Object.assign(Object.create(CPU5288.prototype),structuredClone(state),{disk});
    for(const printer of copy.printers.values())Object.setPrototypeOf(printer,Printer5288.prototype);
    return copy;
  }
  br(n) { return this.words.getUint16(256+2*n); }
  location() { return (this.inCommon?'CFA ':'')+hex(this.pc); }
  codeAt(pc, common) {
    const bytes=common?this.common:this.memory;
    check(bytes && !(pc&3) && pc>=(common?0x100:this.firstInstruction) &&
          pc+4<=(common?bytes.length:this.programLength),
          'Indirizzo fuori programma: '+(common?'CFA ':'')+hex(pc));
    return bytes;
  }
  // The compressed operand names the right half of the pair (p. 158).
  indexed(b, displacement, size) {
    const right=b>>1;
    let address=this.br(right)+displacement;
    if(!(b&1)) {
      check(address+size<=this.memory.length,'Accesso fuori partizione.');
      return {data:this.memory,offset:address};
    }
    check(right>0,'Coppia di registri a 20 bit non valida.');
    address+=(this.br(right-1)&15)*65536;
    check(this.common,'Accesso a 20 bit a '+hex(address,5)+' · carica SYSIPL e PARTS.');
    if(address+size<=this.common.length) return {data:this.common,offset:address,address};
    check(address>=this.base && address+size<=this.base+this.memory.length,
          'Memoria a 20 bit non mappata a '+hex(address,5));
    return {data:this.memory,offset:address-this.base,address};
  }
  readGlobal(a,b,c) {
    check(this.common && a>=128 && a<255,'Tabella non gestita.');
    const common=new DataView(this.common.buffer);
    const entry=common.getUint16(0xf9)+10*(a-128);
    check(entry>=256 && entry+10<=this.common.length,'Descrittore globale fuori area.');
    const len=common.getUint8(entry+6)+1, last=common.getUint16(entry+4);
    const index=b&1?last:this.br(b>>1);
    check(!(common.getUint8(entry+1)&240) && !common.getUint8(entry+7) &&
          index>0 && index<=last && last<=common.getUint16(entry+8),
          'Pagina, indice o formato di tabella non gestito.');
    const from=common.getUint16(entry+2)+(index-1)*len;
    const dest=decimalAddress(c)+(16-len%16)%16;
    check(from+len<=this.common.length && dest>=256 && dest+len<=this.memory.length,
          'Lettura di tabella fuori area.');
    this.memory.set(this.common.subarray(from,from+len),dest);
    if(b&1)this.words.setUint16(256+(b&254),index);
  }
  // Decode a local ENTR into a scratch screen so errors are atomic.
  // GA21-9353-1 pp. 72, 84, 120–134, 354–355.
  previewFormat(index) {
    const word=pos=>{
      check(pos>=0 && pos+2<=this.programLength,'Tabella ENTR fuori modulo.');
      return this.words.getUint16(pos);
    };
    const table=word(0xf9), prompts=word(0x8d);
    const start=word(table+2*index);
    const screen=this.video.slice(), native=this.native.slice(), fields=[];
    let p=start,count=0,recordOffset=0,skipGroup=false,group=null,conditional=false;
    let previewOnly=false;
    const record=word(0xac);
    const byte=()=>{
      check(p<this.programLength,'Formato ENTR troncato.');
      return this.memory[p++];
    };
    // Both fixed and standard prompts can use two extra index bytes (p. 133).
    const promptIndex=(fixed=false)=>{
      const code=byte();
      check(code<128 || (fixed && code===128),'Indice di prompt non valido.');
      if(code!==127)return code;
      const hi=byte(),lo=byte();
      check(hi<64 && lo<128,'Indice esteso o inserimento costante non gestito.');
      return hi*128+lo;
    };
    const length=()=>{
      const v=byte();
      if(v&128)return (v&127)+1;
      check(v===127,'Lunghezza ENTR non gestita.');
      const hi=byte(),lo=byte();
      check(hi<128 && lo>=128,'Lunghezza ENTR non valida.');
      return hi*128+(lo&127)+1;
    };
    check(table && byte()===255 && byte()===15,'Formato locale ENTR non valido.');
    const flags=byte();
    check((flags&0x87)===0x82 && (flags&16),'Avvio ENTR non gestito.');
    if(flags&8){screen.fill(64);native.fill(0);}
    const rc=flags&64?this.screenPosition:0x201;
    let pos=((rc>>8)-1)*80+(rc&255)-1;
    const place=bytes=>{
      check(pos>=0 && pos+bytes.length<=screen.length,'Formato oltre lo schermo 24 × 80.');
      if(!skipGroup){
        screen.set(bytes,pos);
        native.fill(0,pos,pos+bytes.length);
      }
      pos+=bytes.length;
    };
    while(p<this.programLength) {
      const id=byte();
      if(id===15) {
        const control=byte();
        if((control&0x8f)===0x83) {
          check(group===null,'Gruppo condizionale ENTR incompleto.');
          check(!fields.some(f=>f.returnAt) || fields.length===1,'RG con più campi non gestito.');
          this.video=screen;
          this.native=native;
          this.form={index,start,count,fields,record,end:p-2};
          if(previewOnly){
            // Render the record as read. No keyboard events, MD copies or
            // automatic RG exits are simulated for this maintenance format.
            this.form.previewOnly=true;
            this.form.fields=[];
          }else if(this.pauseDetails && ((this.claims===3 && index===6 && !fields.length) ||
                    (this.claims===6 && index===11))){
            // Preserve all bytes on the historical detail page, including
            // non-displayable characters, when returning to the search.
            this.form.fields=[];
            this.form.readOnlyPage=true;
          }else if(!fields.length && conditional && this.pauseDetails)this.form.readOnlyPage=true;
          this.memory[0x88]=0xcf;
          this.words.setUint16(0x89,p-2);
          this.words.setUint16(0x8b,prompts);
          this.writes++;
          return;
        }
        if((control&0x8f)===0x87)continue; // Keyboard flags do not affect this preview.
        // GA21-9353-1 pp. 126, 128. Skipped fields still consume positions.
        if((control&0x9f)===4){
          const indicator=byte();
          check(indicator&128,'Indicatore ENTR non valido.');
          if(control&64){
            check(group===null,'Gruppi condizionali ENTR annidati.');
            group=indicator;conditional=true;
            const on=!!(this.memory[256+((indicator&127)>>3)]&(128>>(indicator&7)));
            skipGroup=on!==!!(control&32);
          }else{
            check(group===indicator,'Fine gruppo ENTR non valida.');
            group=null;skipGroup=false;
          }
          continue;
        }
        check((control&0x8f)===1 && (control&96),'Controllo ENTR non gestito a '+hex(p-2));
        const delta=length()*(control&16?-1:1);
        if(control&64)pos+=delta;
        if(control&32)recordOffset+=delta;
        check(recordOffset>=0 && record+recordOffset<=this.memory.length,'Posizione record ENTR non valida.');
      } else if(id===14) {
        const attr=byte();
        check((attr&0xe0)===0xa0,'Attributo ENTR non valido.');
        place([attr&127]);
      } else if(id===6) {
        // Fixed prompts leave both the screen cursor and record offset alone.
        const whole=this.memory[p]===128,code=promptIndex(true),size=whole?80:length();
        const line=this.memory[0xca],at=(line-1)*80;
        const clear=!code || whole,src=clear?0:word(prompts+2*code);
        check(size<=80 && (clear || (prompts && src && src+size<=this.programLength)),'Prompt fisso fuori modulo.');
        if(!skipGroup && !(this.memory[0xbe]&1)){
          check(line>=1 && line<=24,'Riga del prompt fisso non valida.');
          if(src)screen.set(this.memory.subarray(src,src+size),at);
          else screen.fill(64,at,at+size);
          native.fill(0,at,at+size);
        }
      } else if(id===7) {
        const code=promptIndex();
        check(prompts && code>0,'Indice di prompt non gestito.');
        const src=word(prompts+2*code),size=length();
        check(src && src+size<=this.programLength,'Testo ENTR fuori modulo.');
        place(this.memory.subarray(src,src+size));
        count++;
      } else if([1,2,10,11,0x12,0x31,0x32,0x3a,0x3b,0x41,0x42,0x4b].includes(id)) {
        // GA21-9353-1 pp. 124, 130–131. A short length can be followed
        // by field attributes and a main-storage duplicate table index.
        const bypass=this.memory[p]<127 && this.memory[p+1]===0x83;
        const duplicate=id===1 && this.memory[p]<127 && this.memory[p+1]===0x62 &&
                        this.memory[p+2]===8 && this.memory[p+3]>=128;
        const widthField=this.editor && id===0x3a && this.memory[p]===2 &&
                         this.memory[p+1]===64 && this.memory[p+2]===0x84;
        const attr=this.claims && this.memory[p]<127 && [1,10,11,0x31,0x3b].includes(id)?
          this.memory[p+1]:0;
        const extended=(attr===64 || attr===68) && [129,132].includes(this.memory[p+2]);
        const n=bypass || duplicate || widthField || extended || attr===132?byte()+1:length();
        if(widthField || extended){byte();byte();}
        if(attr===132)byte();
        if(bypass)byte();
        if(duplicate){byte();byte();byte();}
        if(duplicate || (bypass && (id&64)))previewOnly=true;
        check(pos%80+n<=80,'Campo ENTR su più righe non gestito.');
        check(record+recordOffset+n<=this.memory.length,'Record ENTR fuori partizione.');
        if(!bypass && !duplicate && !skipGroup)fields.push({pos,n,type:id&15,offset:recordOffset,...(id&64?{returnAt:p}:{}),...((id&48)===48?{right:true}:id===0x12?{spaceFill:true}:{})});
        // A bypass-only field can occupy the extra line while the status
        // line is visible. Keep the logical cursor for later negative CSPS.
        if(bypass && this.showStatus && pos>=screen.length && pos+n<=screen.length+80)
          pos+=n;
        else place(record?this.memory.subarray(record+recordOffset,record+recordOffset+n):new Uint8Array(n).fill(64));
        recordOffset+=n;
      } else throw Error('Gruppo ENTR '+hex(id,2)+' non gestito a '+hex(p-1));
    }
    throw Error('Fine del formato ENTR assente.');
  }
  keyboardEvent(status,sp,resume,source) {
    const handler=this.words.getUint16(0x90);
    check((this.memory[0x92]&128) && handler && sp>=0x200 && sp+2<=this.memory.length,
          'Richiesto gestore singolo di stato esterno e stack valido.');
    this.codeAt(handler,false);
    this.codeAt(resume,false);
    const addr=resume+(this.base&65535);
    check(addr<65536,'Ritorno tastiera fuori pagina.');
    this.words.setUint16(0x12e,status);
    this.memory[0x80]=(this.memory[0x80]&15)|1;
    this.memory[0x8f]=(this.memory[0x8f]&224)|status;
    this.words.setUint16(sp,addr);
    this.words.setUint16(0x124,sp+2);
    this.keyboardReturn=sp;
    this.lastInput=source+' · stato '+hex(status,2)+' → '+hex(handler);
    return handler;
  }
  // Deliver record advance (06), forward RG (04) or unshifted CMD (02).
  // CMD leaves the record alone. The handler decides whether to cancel ENTR.
  submit(values,command=null) {
    check(!this.form?.previewOnly,'Anteprima in sola lettura. Premi Esc per tornare al menu.');
    const cmd=command!==null;
    check(!cmd || (this.accept===null && Number.isInteger(command) && command>=0 && command<=9),
          'CMD non disponibile.');
    if(this.accept!==null){
      // Acknowledge a single KACCPT message. No physical scan code.
      this.words.setUint16(this.accept,0x0024);
      this.accept=null;this.stop='';this.pc+=4;
      this.lastInput='KACCPT · conferma simulata 24';
      return;
    }
    check(this.form && this.stop && !this.inCommon,'Nessun ENTR in attesa.');
    const {record}=this.form;
    const fields=cmd?[]:this.form.fields;
    check(values.length===fields.length,'Nessun campo disponibile.');
    check((!fields.length || record>=0x200) && !(this.memory[0x80]&1) && !(this.memory[0x10d]&8),
          'Buffer o stato esterno non disponibile.');
    const data=fields.map(({n,type,right,spaceFill},i)=>{
      const value=values[i].toUpperCase();
      // The unselected filters on the two print forms stay blank.
      if(!value && ((this.claims===1 && this.form.index>=9) ||
                    (this.claims===2 && this.form.index===6 && i>0) ||
                    (this.claims===7 && this.form.index===4 && i===1 && values[0]==='1') ||
                    (this.claims===6 && [10,12,13].includes(this.form.index))))
        return new Uint8Array(n).fill(64);
      if(this.claims===6 && [10,12,13].includes(this.form.index) && /^\d$/.test(value) && n===2)
        return Uint8Array.of(240,240+Number(value));
      let text=value;
      if(type===1 && right)text=value.padStart(n,'0');
      else if(type===1 && n>1)text=value.padEnd(n,' ');
      else if(value && (right || spaceFill))text=value.padStart(n,spaceFill?' ':'0');
      const valid=type===1?/^[A-Z0-9 ]+$/.test(text):/^[0-9]+$/.test(value);
      check(text.length===n && valid,
            'Completa il campo '+(i+1)+(type===1?' con lettere o cifre.':' con cifre.'));
      return Uint8Array.from(text,ch=>CP037.indexOf(ch));
    });
    const last=fields[fields.length-1];
    const status=cmd?2:last?.returnAt?4:6;
    const handler=this.keyboardEvent(status,this.br(18),this.pc+4,cmd?'CMD-'+command:'ENTER');
    fields.forEach(({offset,pos},i)=>{
      this.memory.set(data[i],record+offset);
      if(!fields[i].returnAt || !this.cells()[pos].hidden)this.video.set(data[i],pos);
    });
    if(last){
      const refresh=this.words.getUint16(0xd8)+last.pos;
      this.words.setUint16(0xa8,record+last.offset);
      this.words.setUint16(0xaa,refresh);
      this.words.setUint16(0x126,record+last.offset);
      this.words.setUint16(0x128,refresh);
      this.words.setUint16(0x12a,(last.type<<12)|(last.n-1));
    }
    // SC21-7790-1 p. 96. A forward RG exit follows input into the record.
    this.forwardExit=status===4?{at:last.returnAt,end:this.form.end}:null;
    this.commandEntry=cmd?{form:this.form,at:this.pc}:null;
    if(cmd){
      // Keyboard IOB +26/+27, top row 1..0 at scan codes 31..3A.
      this.memory[0xa6]=command===0?0x3a:0x30+command;
      this.memory[0xa7]=0xf0+command;
    }else if(status===4)this.words.setUint16(0x89,last.returnAt);
    else this.memory[0x88]=0;
    this.pc=handler;
    this.form=null;
    this.stop='';
    this.writes++;
  }
  decimal(code,width=16) {
    if(!(code&15)){
      check(code<=0x90,'Costante decimale non valida.');
      return BigInt(code>>4);
    }
    const pos=decimalAddress(code);
    check(pos+width<=this.memory.length,'Registro decimale fuori partizione.');
    let value=0n;
    for(let i=pos;i<pos+width;i++){
      const digit=this.memory[i]&15;
      check(digit<=9,'Cifra decimale non valida.');
      value=10n*value+BigInt(digit);
    }
    return (this.memory[pos+width-1]&240)===208?-value:value;
  }
  storeDecimal(code,value,width=16) {
    const pos=decimalAddress(code);
    check(pos>=256 && pos+width<=this.memory.length,'Destinazione decimale non valida.');
    const negative=value<0n;
    if(negative)value=-value;
    for(let i=width-1;i>=0;i--){
      this.memory[pos+i]=(negative && i===width-1?208:240)+Number(value%10n);
      value/=10n;
    }
    if(value)this.memory[0x10f]|=8;
  }
  // GA21-9353-1 pp. 222–223. Only the P flag selects a partial overlay.
  // For a full load, the start address at +6 is unused (even if nonblank).
  loadRequest(ptr,flags=0) {
    check(ptr+16<=this.memory.length,'Parametri LOAD fuori partizione.');
    check(!(flags&8),'LOAD con overlay parziale non gestito.');
    check(!flags && this.words.getUint16(ptr)===0x4040,
          'LOAD con opzioni o altra partizione non gestito.');
    const device=decodeText(this.memory.subarray(ptr+2,ptr+6)).trim();
    const name=decodeText(this.memory.subarray(ptr+8,ptr+16)).trim();
    check(/^[A-Z0-9]{1,8}$/.test(name),'Nome LOAD non gestito.');
    return {name,device,physical:this.resolveDevice(device)};
  }
  resolveDevice(device) {
    let physical=device.length===4?device:'';
    const m=this.common;
    if(!m)return physical;
    for(let i=m[0xd6]*256+m[0xd7]; !physical && i>=256 && i+4<=m.length && m[i]!==255;){
      const applies=m[i]===240 || m[i]===this.memory[0x23],entries=m[i+1];
      i+=4;
      check(i+4*entries<=m.length,'Tabella dispositivi incompleta.');
      for(let j=0;j<entries;j++,i+=4)
        if(applies && !physical && decodeText(m.subarray(i,i+2))===device)
          physical=hex(m[i+2]*256+m[i+3]);
    }
    return physical;
  }
  // GA21-9353-1 p. 220. SRAT looks up the logical ID in the data set IOB.
  searchResource(dsn,reg) {
    const io=0x40+4*dsn,i=this.words.getUint16(io+2)&0xff80;
    check(i>=512 && i+128<=this.memory.length,'SRAT · IOB fuori partizione.');
    const id=decodeText(this.memory.subarray(i+0x60,i+0x62));
    const physical=id.trim() && id!=='\0\0'?this.resolveDevice(id):'';
    if(physical)this.words.setUint16(256+reg,parseInt(physical,16));
    else {
      this.memory[0x10e]|=2; // I118. The low byte is unspecified; retain it.
      this.memory[256+reg]=this.memory[io];
    }
  }
  // GA21-9353-1 pp. 67, 92–100, 191–194. Pointer I/O. Only reads reach the disk.
  openPointer(a,b,c) {
    const dsn=a&15,io=0x40+4*dsn,m=this.memory,w=this.words;
    const i=w.getUint16(io+2)&0xff80;
    check(dsn && (a&240)===64 && b===255 && !(c&1) &&
          [64,128,192].includes(m[io+1]) && [0,64].includes(m[io+3]&127) && i>=512 && i+128<=m.length &&
          !this.files.has(dsn),'OPEN non gestito · archivio '+dsn);
    const device=decodeText(m.subarray(i+0x60,i+0x62));
    const physical=m[io]?hex(m[io],2)+'00':this.resolveDevice(device);
    if(m[io+1]===64){
      check(['8000','8001'].includes(physical) && w.getUint16(i+0x4c)===0x4094 && m[i+0x13]===64,
            'Stampante o modalità non supportata.');
      m[io]=128;m[io+1]|=2;m[i+0x13]|=128;m[i+8]=0;
      const name=(physical==='8000'?'P1':'P2')+' · '+physical;
      if(!this.printers.has(physical))this.printers.set(physical,new Printer5288(physical));
      this.files.set(dsn,{dsn,i,printer:true,name,physical});
      this.lastAccess=name+' collegata';
      return;
    }
    const floppy=physical==='4000',drive=floppy?this.disk.floppy:this.disk;
    check(drive && (floppy || physical==='4400'),'OPEN · unità non collegata · '+physical);
    const ptr=w.getUint16(i+0x14);
    check(ptr>=512 && ptr+17<=m.length,'Nome archivio fuori partizione.');
    const name=decodeText(m.subarray(ptr,ptr+17)).split(' ')[0];
    let entry=drive.entries.get(name);
    check(entry && entry.position>=w.getUint16(i+0x30),'OPEN · archivio non trovato · '+name+' · '+physical);
    const block=w.getUint16(i+0x1e);
    const mode=w.getUint16(i+0x4c),lrecl=w.getUint16(i+0x1c);
    let pb=w.getUint16(i+0x18);
    const claimIndex=!floppy && [4,9].includes(this.claims) &&
      /^INDSIN(PO|SI|IT|DA|TA)$/.test(name) && [0xc310,0xc610].includes(mode);
    if(claimIndex){
      const empty=mode===0xc310;
      check(!empty || this.claims===9,'Azzeramento indice non previsto.');
      if(empty || !this.claimIndexes.has(name)){
        const data=new Uint8Array((entry.last-entry.first+1)*256);
        this.claimIndexes.set(name,{...entry,size:empty?0:entry.size,data,loaded:empty});
      }
      entry=this.claimIndexes.get(name);
    }
    const {length,size,position,first,last}=entry;
    // These pointer-mode programs reserve only 512 bytes before the
    // next IOB buffer. Redirect the entire logical record into a free
    // 640-byte area below the refresh buffer, never across its neighbour.
    if(!floppy && [1,2,3,4].includes(this.claims) && name==='SINGIOR' &&
       (mode===0xc014 || mode===0xf094) && length===640 && (pb&127)===4){
      check(this.programLength<=0xf100 && w.getUint16(0xd8)>=0xf380 &&
            m.length>=0xf380 && (this.dailyBuffer || !m.subarray(0xf100,0xf380).some(Boolean)) &&
            ![...this.files.values()].some(f=>f.name==='SINGIOR'),
            'Area temporanea per il giornaliero non disponibile.');
      this.dailyBuffer=true;
      pb=0xf105;
      w.setUint16(i+0x18,pb);
    }
    const buffer=pb&0xff80,capacity=(pb&127)*128;
    // GA21-9353-1 pp. 95–96. C010 uses a separate logical buffer.
    // Model two physical buffers synchronously, without speculative reads.
    const pb2=w.getUint16(i+0x20),second=pb2&0xff80;
    const dual=mode===0xc010 && !!(m[i+0x13]&32);
    if(dual)check(!floppy && length===256 && capacity===256 && (pb2&127)===2 &&
                  second>=512 && second+256<=m.length && Math.abs(second-buffer)>=256,
                  'OPEN · doppio buffer non valido · '+name);
    const rebuild=claimIndex && mode===0xc310;
    check((rebuild || [0x8610,0x8010,0x8014,0xa014,0xb050,0xb054,0xf090,0xf094,0xf690,0xb650,0xc610,0xc010,0xc014].includes(mode)) && !(m[i+0x13]&128) &&
          ((mode&0x600)===0x600 || rebuild || dual || (!(m[i+0x13]&32) && !pb2)) &&
          capacity>=Math.max(256,length) && buffer+capacity<=m.length && buffer>=512 &&
          (!block || block===256) && (!lrecl || lrecl===length),
          'OPEN · formato non supportato · '+name+' · '+hex(mode));
    if((mode&0x600)===0x600){
      const table=w.getUint16(0x18)+8*m[i+0x41];
      check(table>=512 && table+8<=m.length && m[i+0x41]<128,'Tabella indice non valida.');
      const dest=w.getUint16(table),skip=m[table+5],stride=m[table+4]+1+skip;
      const limit=w.getUint16(table+6),key=w.getUint16(i+0x44)-1;
      const count=size/length;
      check(limit>=2 && dest>=512 && dest+limit*stride<=m.length && skip===3 &&
            key>=0 && stride>skip && stride-skip<=m[i+0x46]+1 && key+stride-skip<=length &&
            count>=0 && count<=65535,'Dimensioni indice non supportate · '+name);
      const delta=w.getUint16(i+0x42)||Math.max(1,Math.ceil((count-1)/(limit-1)));
      check(1+Math.ceil((count-1)/delta)<=limit,'Indice troppo piccolo.');
      if(count){
        this.pending={index:true,dsn,name,i,table,dest,stride,skip,key,count,delta};
        this.stop='Indice · '+name;
      }else w.setUint16(table+2,0);
    }
    const abs=i+(this.base&65535);
    const previous=Array.from(this.files.values()).filter(f=>!f.printer && f.floppy===floppy).at(-1);
    const chain=floppy?0x40:0x44;
    if(previous){
      m[previous.i]&=253;
      m[i+2]=this.common[chain+1];m[i+3]=this.common[chain+2]&143;
    }
    this.common.set([0,abs>>8,64|(abs&128)|(this.base>>16),0],chain);
    m[io]=chain;m[io+1]|=2;m[io+3]|=64;
    m[i]=2;m[i+8]=0;m[i+0x13]|=128;
    w.setUint16(i+0x1c,length);
    w.setUint16(i+0x1e,256);
    w.setUint16(i+0x30,position);
    const put24=(pos,x)=>{m[pos]=x>>16;w.setUint16(pos+1,x);};
    put24(i+0x38,1+size/length);
    put24(i+0x3b,Math.floor((last-first+1)*(floppy?1024:256)/length));
    m.fill(0,i+0x67,i+0x6a);
    if(!(mode&4))m.set(entry.label,buffer);
    this.files.set(dsn,{dsn,i,name,entry,floppy,mode,...(dual?{buffers:[pb,pb2]}:{})});
    this.lastAccess='OPEN · '+name+' · '+size/length+' record';
  }
  // Inferred from the runtime's E3 4n/5n templates alongside OPEN.
  // Limit to clean files on our read-only image, with no label options.
  closeReadOnly(dsn) {
    const file=this.files.get(dsn);
    check(file && !this.pending,'Chiusura senza archivio aperto.');
    const {i}=file,m=this.memory;
    m[i]&=253;m[i+2]=0;m[i+3]=0;m[i+8]=0;m[i+0x13]&=127;
    m[0x41+4*dsn]&=253;
    this.files.delete(dsn);
    this.lastAccess='Chiusura simulata · '+file.name;
    if(file.printer)return;
    const siblings=Array.from(this.files.values()).filter(f=>!f.printer && f.floppy===file.floppy);
    let hi=0,lo=0;
    for(const entry of siblings){
      const addr=entry.i+(this.base&65535);
      m[entry.i]&=253;
      m[entry.i+2]=hi;m[entry.i+3]=lo;
      hi=addr>>8;lo=(addr&128)|(this.base>>16);
    }
    const head=siblings.at(-1);
    if(head)m[head.i]|=2;
    this.common.set([0,hi,lo|64,0],file.floppy?0x40:0x44);
  }
  driveFor(file) { return file.floppy?this.disk.floppy:this.disk; }
  // Only the current or next fixed-length record on an open, writable
  // diskette data set. Never write into a program, the 4400 or a host file.
  floppyTarget(op,a,b,c){
    const f=this.files.get(a&15);
    if(!f?.floppy || !this.disk.floppy?.writeRecords || c!==8 || (a&0xa0) ||
       f.entry.label[43]!==CP037.indexOf('I') || !(this.memory[f.i+0x13]&128))return null;
    const catalog=f.name==='DIRLISTF' && f.entry.length===40 && f.mode===0xc610;
    if(!catalog && !(f.mode===0xf090 && op===0x30 && b===255 && a<16))return null;
    if(b!==255 && !(catalog && b===2 && (a&16)))return null;
    return f;
  }
  writeFloppy(f,op,a,b){
    const drive=this.driveFor(f),{entry:e,i,name}=f,w=this.words;
    const data=drive.records(name),size=e.length,src=w.getUint16(i+12),count=data.length/size;
    check(src>=512 && src+size<=this.memory.length && size===w.getUint16(i+0x1c) &&
          drive.entries.get(name)===e,'Buffer di scrittura 4000 non valido.');
    let number=w.getUint16(i+0x68);
    const insert=op===0x31;
    check(number>=1 && number<=count+1,'Posizione di scrittura 4000 non valida.');
    const row=this.memory.slice(src,src+size);
    if(b!==255)this.localFormat(src,b,row);
    if(op===0x35){
      check(e.label[122]!==64 && e.label[122]!==0 && number<=count,'Manca il marcatore di cancellazione.');
      row[size-1]=e.label[122];
    }
    if(f.mode===0xc610){
      check(w.getUint16(i+0x44)===1 && this.memory[i+0x46]===16,'Tracciato indice non gestito.');
      // Recompute the insertion point in EBCDIC order after a failed READ.
      const compare=n=>{
        for(let j=0;j<17;j++){
          const diff=data[n*size+j]-row[j];
          if(diff)return diff;
        }
        return 0;
      };
      let n=0;
      while(n<count && compare(n)<0)n++;
      const match=n<count && compare(n)===0;
      if(insert || a&16){
        check(!match || drive.deleted(e,n+1),'Nome documento già presente.');
        number=n+1;
      }else check(match && number===n+1,'Il nome della voce non coincide.');
      if(op!==0x35)row[size-1]=64;
      const expand=!match;
      const out=new Uint8Array(data.length+(expand?size:0));
      out.set(data.subarray(0,n*size));out.set(row,n*size);
      out.set(data.subarray((n+(expand?0:1))*size),(n+1)*size);
      drive.writeRecords(name,out);
    }else{
      check(f.current?.record===number && number<=count,'Serve prima una lettura del record.');
      data.set(row,(number-1)*size);drive.writeRecords(name,data);
    }
    for(const other of this.files.values())if(other.entry===e){
      other.buffer=null;other.previousBuffer=null;other.current=null;
      w.setUint16(other.i+0x39,1+e.size/size);
    }
    w.setUint16(i+0x68,number);this.memory[i+8]=0;
    this.lastAccess='4000 · '+name+' · record '+number+' su copia';
  }
  // GA21-9353-1 p. 225. Model only a WRT of an existing, just-read
  // record, with no edit format, no key change and no change of extent.
  printUpdate(a,b,c) {
    const file=this.files.get(a&15);
    if(!this.printUpdates || !file || file.floppy || file.printer || b!==255)return null;
    const claim=this.claims && (([0xc014,0xf094].includes(file.mode) &&
      ['STORSIN','SINGIOR'].includes(file.name)) ||
      (this.claims===1 && ((file.mode===0xf690 && file.name==='REPSIN') ||
        (file.mode===0xf094 && file.name==='PORTAFRC'))));
    if(!claim && !Array.from(this.files.values()).some(f=>f.printer))return null;
    const {mode,entry,i,current}=file,w=this.words;
    if(!current || w.getUint16(i+0x4c)!==mode || !(this.memory[i+0x13]&128))return null;
    const record=w.getUint16(i+0x68),src=w.getUint16(i+12);
    if(record!==current.record || !record ||
       record*entry.length>entry.size || src<512 || src+entry.length>this.memory.length ||
       entry.length!==w.getUint16(i+0x1c))return null;
    if((mode===0xf094 || claim) && a>>4===8 && c<255){
      const target=c&1?w.getUint32(256+(c&254)):this.br(c>>1);
      if(record!==target || src!==current.src)return null;
    }else if((mode===0xf690 || (mode===0xc610 && this.moduleName==='RITPRO' && file.name==='ANAPROD')) && a<16 && c===8){
      // In non-pointer mode the program can select another logical buffer
      // between READ and WRT. Verify the complete indexed key there.
      if(!current.key || current.offset!==w.getUint16(i+0x44)-1 ||
         current.key.length!==this.memory[i+0x46]+1 || !current.key.every((x,j)=>this.memory[src+current.offset+j]===x))return null;
    }else return null;
    return {file,record,src};
  }
  claimIndexTarget(a,b,c){
    const f=this.files.get(a);
    return b===255 && c===8 && f?.entry && this.claimIndexes.get(f.name)===f.entry?f:null;
  }
  writeClaimIndex(file,insert){
    const {entry:e,i}=file,w=this.words,src=w.getUint16(i+12),size=e.length;
    const key=this.memory[i+0x46]+1,count=e.size/size;
    check(e.loaded && w.getUint16(i+0x44)===1 && [12,13,14].includes(size) &&
          key<=size && key>0 && src>=512 && src+size<=this.memory.length &&
          (this.memory[i+0x13]&128),'Indice dei sinistri non valido.');
    const row=this.memory.subarray(src,src+size);
    const compare=(n,width)=>{
      for(let j=0;j<width;j++){
        const d=e.data[n*size+j]-row[j];
        if(d)return d;
      }
      return 0;
    };
    let n=0,hi=count;
    while(n<hi){
      const mid=(n+hi)>>1;
      if(compare(mid,key)<0)n=mid+1;else hi=mid;
    }
    // At end of data the runtime uses WRT instead of WRTI to append.
    if(insert || (n===count && w.getUint16(i+0x68)===count+1)){
      check(e.size+size<=e.data.length,'Indice dei sinistri pieno.');
      check(n===count || compare(n,key)!==0,'Chiave duplicata nell’indice dei sinistri.');
      e.data.copyWithin((n+1)*size,n*size,e.size);
      e.size+=size;
    }else check(n<count && compare(n,key)===0,'Chiave non trovata nell’indice dei sinistri.');
    e.data.set(row,n*size);
    w.setUint16(i+0x39,1+e.size/size);
    w.setUint16(i+0x68,n+1);
    this.memory[i+8]=0;
    file.buffer=file.current=null;
    this.ramWrites++;
    this.lastAccess='Indice in RAM · '+e.name+' · record '+(n+1);
  }
  savePrintUpdate({file,record,src}) {
    let records=this.overlay.get(file.name);
    if(!records)this.overlay.set(file.name,records=new Map());
    records.set(record,this.memory.slice(src,src+file.entry.length));
    for(const f of this.files.values()){
      if(!f.floppy && f.name===file.name)f.buffer=null;
    }
    this.memory[file.i+8]=0;
    this.ramWrites++;
    this.lastAccess='WRT in RAM · '+file.name+' · record '+record;
  }
  async readRange(file,start,n) {
    if(file.entry.data && this.claimIndexes.get(file.name)===file.entry){
      const e=file.entry;
      if(!e.loaded){
        e.data.set(await this.disk.read(file.name));
        e.loaded=true;
      }
      check(start>=0 && start+n<=e.size,'Lettura fuori indice temporaneo.');
      return e.data.slice(start,start+n);
    }
    const data=await this.driveFor(file).read(file.name,start,n);
    const records=!file.floppy && this.overlay.get(file.name);
    if(!records)return data;
    const bytes=data.slice(),len=file.entry.length;
    for(let r=1+Math.floor(start/len);r<=Math.ceil((start+n)/len);r++){
      const row=records.get(r);
      if(!row)continue;
      const offset=(r-1)*len-start;
      bytes.set(row.subarray(Math.max(0,-offset),Math.min(len,n-offset)),Math.max(0,offset));
    }
    return bytes;
  }
  async buildIndex(req) {
    const {name,i,table,dest,stride,skip,key,count,delta}=req;
    const {length}=this.files.get(req.dsn).entry;
    const keys=[];
    // The first and last records are always included (SC21-7790-1 p. 39).
    for(let r=1;;r=Math.min(count,r+delta)){
      const offset=(r-1)*length+key;
      const bytes=await this.readRange(this.files.get(req.dsn),offset,stride-skip);
      keys.push(...bytes,r>>16,(r>>8)&255,r&255);
      if(r===count)break;
    }
    check(this.pending===req,'Indice superato.');
    this.memory.set(keys,dest);
    this.words.setUint16(table+2,keys.length/stride);
    this.words.setUint16(i+0x42,delta);
    this.pending=null;this.stop='';
  }
  startRead(a,b,c) {
    // GA21-9353-1 p. 191. Both READ modes wait for finishRead in this model.
    a&=~0x40;
    const file=this.files.get(a&15);
    check(file && file.dsn===(a&15) && b===255,'READ senza file compatibile.');
    const {i,entry,name}=file,w=this.words;
    let pb=w.getUint16(i+0x18);
    if(file.buffers){
      check(pb===file.buffers[0] && w.getUint16(i+0x20)===file.buffers[1],
            'READ · doppio buffer modificato.');
      if(file.buffer?.pb===pb)pb=file.buffers[1];
    }
    const addr=pb&0xff80,capacity=(pb&127)*128;
    if(a>>4===8 && (this.memory[i+0x4c]&2)){
      const key=w.getUint16(i+0x44)-1,len=this.memory[i+0x46]+1;
      const src=decimalAddress(c)+(len>16?32:16)-len;
      check((this.memory[i+0x13]&1) && (c&15) && len<=32 && src+len<=this.memory.length &&
            key>=0 && key+len<=entry.length,'Chiave non supportata.');
      this.pending={search:true,direct:true,file,key,argument:this.memory.slice(src,src+len)};
      this.stop='READ · ricerca su '+name;
      return;
    }
    const current=w.getUint16(i+0x68);
    let record=a>>4===8 && c<255?
      (c&1?w.getUint32(256+(c&254)):this.br(c>>1)):
      a>>4===0 && c>=7 && c<=9?current+c-8:0;
    check((a>>4===8 && c<255 && (this.memory[i+0x4c]&2)===0) ||
          (a>>4===0 && c>=7 && c<=9),'Metodo di lettura non supportato.');
    if(!file.floppy && this.legacyList && name==='INDANAG' && a<16 && c===9 &&
       entry.length===11 && entry.label[122]===0x6c && record<=entry.size/entry.length){
      this.pending={listing:true,file,record};
      this.stop='READ · indice anagrafico';
      return;
    }
    if(file.floppy && a<16 && c===9){
      while(this.disk.floppy.deleted(entry,record))record++;
    }
    if(!record || record>entry.size/entry.length){
      return this.fileStatus(file,record?0x3701:0x3412,this.pc+4);
    }
    check(!(this.memory[i+0x4c]&2) || (file.mode===0xc610 && a<16 && c===9),
          'Lettura sequenziale con indice non gestita.');
    const offset=(record-1)*entry.length;
    check(record>0 && offset<entry.size && addr>=512 && capacity>=256 &&
          addr+capacity<=this.memory.length,'READ · posizione o buffer non supportato · '+name);
    const caches=file.buffers?[file.buffer,file.previousBuffer]:[file.buffer];
    const cache=caches.find(x=>x && (file.buffers || x.pb===pb) &&
                             offset>=x.start && offset+entry.length<=x.end);
    if(cache){
      this.deliverRecord(file,(cache.pb&0xff80)+offset-cache.start,record);
      this.lastAccess='READ · '+name+' · record '+record+' in memoria';
      return;
    }
    // A logical record may straddle a 256-byte boundary. Refill from that
    // record if the aligned read would return only its first part.
    const aligned=offset-offset%256;
    const start=offset+entry.length>aligned+capacity?offset:aligned;
    const n=Math.min(capacity,entry.size-start);
    check(offset+entry.length<=start+n && record<=65535,'Record fuori buffer.');
    this.pending={dsn:file.dsn,name,start,n,record,i,addr,pb,logical:addr+offset-start};
    this.stop='READ · '+name+' · '+record;
  }
  deliverRecord(file,logical,record) {
    const {i,entry}=file,w=this.words;
    if(this.legacyList && file.name==='PORTAFRC' && file.mode===0xb054 && entry.length===512){
      // STAANA expects an earlier layout. Translate a fresh physical buffer
      // once, including when a later read reuses a cached record.
      const block=[file.buffer,file.previousBuffer].find(b=>b && (b.pb&0xff80)===logical);
      check(block && block.end-block.start===512 && (block.pb&127)===4,
        'Buffer portafoglio non compatibile.');
      if(!block.translated){
        const row=this.memory.slice(logical,logical+512);
        this.memory.set(row.subarray(53,56),logical+97);
        this.memory.set(row.subarray(94,99),logical+100);
        this.memory.set(row.subarray(100,161),logical+127);
        block.translated=true;
      }
      // Break a name/street group on code change, including homonyms.
      if(!this.memory.subarray(logical+100,logical+105).every((x,j)=>x===this.memory[0x580+j]))
        this.memory[0xb28]=0;
    }
    if(this.memory[i+0x4d]&4)w.setUint16(i+0x0c,logical);
    else {
      const dest=w.getUint16(i+0x0c);
      check(dest>=512 && dest+entry.length<=this.memory.length,'Buffer logico non valido.');
      this.memory.copyWithin(dest,logical,logical+entry.length);
    }
    w.setUint16(i+0x68,record);
    file.current={record,src:w.getUint16(i+12)};
    this.memory[i+8]=0;
  }
  fileStatus(file,code,resume) {
    const {i,name}=file,w=this.words,category=(code>>8)&15;
    file.current=null;
    const sp=this.br(18),handler=w.getUint16(i+0x10);
    check(!this.inCommon && (this.memory[i+0x12]&128) && sp>=512 &&
          sp+2<=this.memory.length && this.keyboardReturn===null,'Stato esterno non supportato.');
    this.codeAt(handler,false);
    w.setUint16(i+4,code);
    this.memory[i+15]=category;
    w.setUint16(0x12c,i);
    w.setUint16(0x12e,category);
    w.setUint16(sp,resume+(this.base&65535));
    w.setUint16(0x124,sp+2);
    this.lastAccess=name+' · stato '+hex(code);
    return handler;
  }
  // GA21-9353-1 pp. 196–197. Binary SEARCH has one length/position/mask.
  startSearch(a,c) {
    const file=this.files.get(a&15),src=this.br(c>>1);
    check(file && !(this.memory[file.i+0x4d]&4) && src+4<=this.memory.length &&
          file.entry.size>0,'SEARCH senza archivio o maschera valida.');
    const length=this.words.getUint16(src),key=this.words.getUint16(src+2)-1;
    check(length>0 && key>=0 && key+length<=file.entry.length &&
          src+4+length<=this.memory.length,'Maschera SEARCH fuori area.');
    this.pending={search:true,file,key,argument:this.memory.slice(src+4,src+4+length)};
    this.stop='SEARCH · '+file.name;
  }
  async searchKey(req) {
    const {file,key,argument}=req,{i,entry,name}=file,{length,size}=entry;
    if(!size){
      this.pc=this.fileStatus(file,0x3703,this.pc);
      this.pending=null;this.stop='';return;
    }
    let low=0,high=size/length;
    // Lower bound, including the first duplicate. Read only the key bytes.
    while(low<high){
      const mid=Math.floor((high+low)/2);
      const bytes=await this.readRange(file,mid*length+key,argument.length);
      let diff=0;
      for(let j=0;j<bytes.length && !diff;j++)diff=bytes[j]-argument[j];
      if(diff<0)low=mid+1;else high=mid;
    }
    // Keyed READ and binary SEARCH have different miss semantics. For
    // these 4400 IOBs the COBOL runtime needs 3702 and the logical buffer
    // unchanged beyond the last key (SC21-7790-1, keyed data sets).
    if(req.direct && !file.floppy && (file.mode===0xf690 || file.mode===0xb650)){
      const marker=entry.label[122];
      if(marker && marker!==64){
        while(low<size/length && (await this.readRange(file,(low+1)*length-1,1))[0]===marker)low++;
      }
      check(req===this.pending,'Lettura per chiave superata.');
      if(low===size/length){
        this.words.setUint16(i+0x68,low+1);
        this.pc=this.fileStatus(file,0x3702,this.pc);
        this.pending=null;this.stop='';return;
      }
    }
    const end=low===size/length, index=end?low-1:low;
    const dest=this.words.getUint16(i+0x0c);
    check(dest>=512 && dest+length<=this.memory.length,'Buffer logico non valido.');
    const data=await this.readRange(file,index*length,length);
    check(this.pending===req,'Ricerca superata.');
    this.memory.set(data,dest);
    this.words.setUint16(i+0x68,index+1);
    file.current={record:index+1,src:dest,offset:key,key:data.slice(key,key+argument.length)};
    this.lastAccess=name+' · record '+(index+1);
    if(end || (file.floppy && this.disk.floppy.deleted(entry,index+1)) || !argument.every((x,j)=>data[key+j]===x))
      this.pc=this.fileStatus(file,end?0x3703:0x3702,this.pc);
    this.pending=null;this.stop='';
  }
  async finishRead() {
    const req=this.pending;
    check(req,'Nessuna lettura in corso.');
    if(req.listing){
      const {file}=req,{i,entry}=file,{length,size}=entry;
      if(!file.listingBytes)file.listingBytes=await this.readRange(file,0,size);
      check(req===this.pending,'Lettura superata.');
      let n=req.record;
      while(n<=size/length && file.listingBytes[n*length-1]===entry.label[122])n++;
      if(n>size/length)this.pc=this.fileStatus(file,0x3701,this.pc);
      else {
        const pos=this.words.getUint16(i+12);
        check(pos>=512 && pos+length<=this.memory.length && !(file.mode&4),'Buffer indice non valido.');
        this.memory.set(file.listingBytes.subarray((n-1)*length,n*length),pos);
        this.words.setUint16(i+0x68,n);
        file.current={record:n,src:pos};this.memory[i+8]=0;
        this.lastAccess='READ · '+entry.name+' · record '+n;
      }
      this.pending=null;this.stop='';return;
    }
    if(req.index)return this.buildIndex(req);
    if(req.search)return this.searchKey(req);
    const {name,start,n,record,i,addr,logical}=req;
    const bytes=await this.readRange(this.files.get(req.dsn),start,n);
    check(req===this.pending,'Lettura superata.');
    this.memory.set(bytes,addr);
    const file=this.files.get(req.dsn);
    if(file.buffers)file.previousBuffer=file.buffer;
    file.buffer={pb:req.pb,start,end:start+n};
    this.deliverRecord(file,logical,record);
    this.lastAccess='READ · '+name+' · record '+record+' → '+hex(logical);
    this.pending=null;this.stop='';
  }
  // GA21-9353-1 pp. 119, 134–138, 192. Local, unconditional REBF with
  // forward displacements. WRBF also supports widening a binary field.
  localFormat(addr,format,output=null){
    const w=this.words,m=this.memory,table=w.getUint16(0x24),entry=table+2*(format-1);
    check(format>0 && format<128 && table>=256 && entry+2<=this.programLength,
          'Tabella REBF non valida.');
    let p=w.getUint16(entry),right=0;
    check(p>=256 && p+3<=this.programLength && w.getUint16(p)===65535 && m[p+2]===64,
          'Formato REBF condizionale o assente.');
    const fields=[];
    for(p+=3;p+6<=this.programLength;p+=6){
      const step=m[p];
      let displacement=step&31;
      if(step&128){
        check(p+8<=this.programLength && !(m[p+2]&~32),'Spostamento REBF non valido.');
        displacement=displacement*256+m[p+1];
        p+=2;
      }
      const flags=m[p+1],n=m[p+2]+1,width=m[p+3]+1,dest=w.getUint16(p+4);
      right+=displacement;
      check(!(step&64) && ((flags===0x60 && width===n) || (output && !flags && width<=n)) &&
            right>=n-1 && addr>=256 && addr+right<m.length && dest>=256 && dest+width<=m.length,
            'Campo REBF non gestito o fuori area.');
      if(output){
        check(right<output.length,'Campo WRBF fuori area.');
        output.fill(0,right-n+1,right-width+1);
        output.set(m.subarray(dest,dest+width),right-width+1);
      }else fields.push([dest,m.slice(addr+right-n+1,addr+right+1)]);
      if(m[p]&32){
        for(const [to,bytes] of fields)m.set(bytes,to);
        return right+1;
      }
    }
    throw Error('Formato REBF troncato.');
  }
  // Global edit format with short forward fields, binary or hexadecimal.
  formatBuffer(addr,format,length) {
    const m=this.common,w=new DataView(m.buffer,m.byteOffset,m.length);
    const entry=w.getUint16(0xee)+3*(format-128);
    check(entry>=256 && entry+3<=m.length && !m[entry] && addr>=256 &&
          (length===null || length>0) && addr+length<=this.memory.length,'WRBF fuori area.');
    let p=w.getUint16(entry+1),right=0,extent=0;
    check(w.getUint16(p)===65535 && m[p+2]===64,'Formato WRBF condizionale.');
    p+=3;
    // BRb=FF means that unwritten bytes must retain their current value.
    const out=length===null?this.memory.slice(addr):new Uint8Array(length).fill(64);
    for(;p+6<=m.length;p+=6){
      const step=m[p],flags=m[p+1],n=m[p+2]+1,size=m[p+3]+1,src=w.getUint16(p+4);
      right+=(step&64?-1:1)*(step&31);
      extent=Math.max(extent,right+1);
      check(!(step&128) && right>=n-1 && right<out.length && src+size<=this.memory.length,
            'Campo WRBF fuori area.');
      if(flags===0 && size===n)out.set(this.memory.subarray(src,src+n),right-n+1);
      else if(flags===48 && size===1 && n===1)out[right]=CP037.indexOf(hex(this.memory[src]&15,1));
      else if(flags===48 && n===size*2){
        for(let j=0;j<size;j++){
          const text=hex(this.memory[src+j],2);
          out[right-n+1+2*j]=CP037.indexOf(text[0]);
          out[right-n+2+2*j]=CP037.indexOf(text[1]);
        }
      }
      else throw Error('Modifica WRBF non gestita.');
      if(step&32){this.memory.set(length===null?out.subarray(0,extent):out,addr);return;}
    }
    throw Error('Formato WRBF troncato.');
  }
  inspect() {
    const p = this.pc;
    const code=this.codeAt(p,this.inCommon);
    let [op,a,b,c] = code.subarray(p,p+4);
    const bytes=hex(new DataView(code.buffer,code.byteOffset+p,4).getUint32(0),8);
    let prefix='';
    if(op===0xa5) {
      // INXEQ uses the caller's PC, including for skips and short branches.
      const source=(b*256+c)&~3, byte=(c+1)&3;
      this.codeAt(source,this.inCommon);
      const ins=Uint8Array.from(code.subarray(source,source+4));
      if(a&1){
        check(a<255,'Modificatore INXEQ fuori registro.');
        for(let i=0;i<4;i++)ins[i]|=this.memory[256+(a&254)+i];
      } else ins[byte]|=this.br(a>>1)&255;
      prefix='INXEQ '+hex(source)+' → ';
      [op,a,b,c]=ins;
    }
    const target = b*256+c;
    const reg = v => 'BR'+(v>>1);
    const base = v => v&1?reg(v-2)+'(4)':reg(v);
    const relative=p+4+4*((c<<24)>>24);
    let name;
    if (op===0xca && !(a&1) && !(b&1))
      name = 'CRTMM '+[reg(a),reg(b),reg(c)].join(' ')+(c&1?'':' NC');
    else if(op===0xc4 && !a && !target && this.common) name='KATTCH · simulato';
    else if(op===0xc7 && !target && (a===12 || a===13)) name=a===12?'DISPEX':'DISPST';
    else if(op===0xc7 && a===9 && !(b&1) && !(c&1) && this.disk)name='KACCPT';
    else if(op===0xc7 && a===17 && !(b&1) && !c && [41,42].includes(this.br(b>>1)&255))
      name=(this.br(b>>1)&255)===41?'KEYOP · cancella video':'KEYOP · cancella stato';
    else if((op===0xc7 || op===0xf7) && a===8 && !(b&1) && !c)name='KEYOP 08 '+reg(b);
    else if(((op===0xcf && (!a || (this.editor && a===128 && b===3))) ||
             (op===0xff && !a && b===3 && this.moduleName==='INQTRA')) && !c && this.attached)
      name='ENTR · formato locale '+hex(b,2);
    else if(op===0xcf && a===64 && !target && this.inCommon && this.lastInput?.startsWith('CMD-7 '))
      name='Fine lavoro · richiesta di caricamento nel sistema · Esc per il menu';
    else if (op===3 && !(a&1) && !(target&2))
      name = 'IF '+reg(a)+(target&1?' NOT':' IS')+' 0 GOTO '+hex(target&0xfffc);
    else if (op===6 && !(a&1)) name = 'DECR '+reg(a)+' GOTO '+hex(target);
    else if (op===0 && a===0) name = 'GOTO '+hex(target);
    else if(op===8 && a>=2) name=(a&1?'GOTAB ':'GOTO ')+reg(a)+' '+hex(target);
    else if (op===0x2e && !a && !target) name = 'LOAD';
    else if(op===0x2e && target && this.common && !(a&~0x0d))
      name='LOAD'+(a&8?' P':'')+(a&4?' A':'')+(a&1?' E':'')+' ['+hex(target)+']';
    else if((op===0xe3 || op===0x23) && this.disk && (a&15) && (a&224)===64 && !target)
      name='Chiusura simulata · archivio '+(a&15);
    else if(op===0x30 && !(a&128) && c===8 && this.files.get(a&15)?.printer)
      name='WRT · '+this.files.get(a&15).name;
    else if((op===0x30 || op===0x31) && this.claimIndexTarget(a,b,c))
      name=(op===0x31?'WRTI':'WRT')+' · indice in RAM';
    else if(op===0x30 && this.disk && this.printUpdate(a,b,c))name='WRT · aggiornamento in RAM';
    else if([0x30,0x31,0x35].includes(op) && this.disk && this.floppyTarget(op,a,b,c))
      name=(op===0x30?'WRT':op===0x31?'WRTI':'WRTS')+' · copia 4000';
    else if((op===0x30 || op===0x31) && this.disk)
      name=(op===0x31?'WRTI':'WRT')+' · scrittura su disco bloccata';
    else if(op===0x3c && !(a&1) && b===255 && !(c&1))name='WRBF · spazi';
    else if(op===0x3c && !(a&1) && b>0 && b<128 && c===255)name='WRBF locale '+hex(b,2);
    else if(op===0x3c && !(a&1) && b>=128 && b<255 && (c===255 || !(c&1)) && this.common)name='WRBF '+hex(b,2);
    else if(op===0x21 && !(a&1) && b>0 && b<128 && !c)name='REBF '+hex(b,2);
    else if(op===0x2d && !a && !target)name='SYSUNL';
    else if(op===0x24 && (a>>4)===4 && b===255 && !(c&1) && this.disk)name='SEARCH B · archivio '+(a&15);
    else if(op===0x20 && this.disk)name='READ · archivio '+(a&15);
    else if(op===0x26 && this.disk && !(a&48) && b===255 && !c)name='POSN '+(a&128?'EOD':'BOE')+' · archivio '+(a&15);
    else if(op===0xab && a<255)name=reg(a)+' /= ['+hex(target)+']';
    else if(op===0x2b && a>0x40 && a<=0x4f && b===255 && !(c&1))
      name='SRAT DS'+(a&15)+' '+reg(c);
    else if(op===0x22 && this.common)name='OPEN · archivio '+(a&15);
    else if(op===0x25 && (a&15) && !(target&2))name='IFDSI '+(a>>4)+' DS'+(a&15)+(target&1?' NOT':'')+' ON GOTO '+hex(target&~3);
    else if (op===11 && !a && target===0x141 && !this.common) name = 'CALL CFLOAD01';
    else if (op===11 && !a && (target&3)===1) name='CALL CFA '+hex(target&~3);
    else if (op===11) name=(a&1?'CALLTB ':'CALL ')+(a?reg(a)+' ':'')+hex(target);
    else if(op===12 && !target)
      name=(a&1?'RETEXT':'RETURN')+(a>1?' '+reg(a):'');
    else if(op===12 && a===1 && (target&~3) && !(target&2))
      name='ENABLE '+hex(target&~3)+(target&1?'':',POP');
    else if((op===0xcd || op===0xfd) && a===1 && !target)name='RESMXT';
    else if((op===0xc7 || op===0xf7) && a===5 && !target)name='CNENTR';
    else if(op===0x36 && !target && (!a || this.files.has(a)))name='WAIT '+a;
    else if(op===0x4e || op===0x4c)name='SKIP ['+hex(target)+'] '+(op===0x4e?'=':'≠')+' '+hex(a,2);
    else if(op===0x17 && (b&15) && (a&15) && a!==b)name='DIV16 '+hex(b,2)+' / '+hex(c,2);
    else if(op===0x12 && (b&15))name='DIV32 '+hex(b,2)+' / '+hex(c,2);
    else if(op>=0x60 && op<=0x67)name=(op<100?'IF ':'IFD ')+hex(a,2)+' '+['NE','GT','EQ','GE'][op&3]+' '+hex(b,2)+' GOTO '+hex(relative);
    else if(op===0x18)name='MUL '+hex(b,2)+' × '+hex(c,2);
    else if(op===0x10 || op===0x11)name='R'+(decimalAddress(a)/16-16)+(op===16?' ADD':' SUB')+' '+hex(b,2)+' '+hex(c,2);
    else if(op===5 && !(target&2))name='IF R'+(decimalAddress(a)/16-16)+(target&1?' NOT':' IS')+' − GOTO '+hex(target&~3);
    else if(op===0xa7)name='DECBIN '+hex(decimalAddress(a))+' → '+hex(target);
    else if(op===0xaa && !(a&1))name=reg(a)+' *= ['+hex(target)+']';
    else if (op===64 || op===65) name=(op===64?'SON ':'SOFF ')+[a,b,c].slice(0,
      [a,b,c,255].indexOf(255)).map(n=>'I'+n).join(' ');
    else if ((op===4 || op===7) && a!==255 && !(target&2))
      name=(op===4?'IFR ':'IF ')+'I'+a+(target&1?' NOT':'')+' ON GOTO '+hex(target&~3);
    else if(op===0x42) name='SKIP ('+reg(a)+(a&1?' LO':' HI')+' & '+hex(b,2)+') = '+hex(c,2);
    else if(op>=0x6c && op<=0x6f && !(a&1) && !(b&1))
      name='IF '+reg(a)+' '+['NE','GT','EQ','GE'][op-0x6c]+' '+reg(b)+' GOTO '+hex(relative);
    else if(op>=0x68 && op<=0x6b && (!(a&1) || (op&1)))
      name='IFH '+reg(a)+' '+(a&1?(op===0x69?'LT':'LE'):['NE','GT','EQ','GE'][op-0x68])+' '+hex(b,2)+' GOTO '+hex(relative);
    else if(op>=0x94 && op<=0x97 && a<254 && !(op&a&1))
      name=reg(a)+'(4) '+(op&2?'-=':'+=')+' '+(op&1?hex(target):'['+hex(target)+'] ('+(2-(a&1))+')');
    else if(immediateOps[op] && !(a&1))
      name=reg(a)+' '+immediateOps[op]+'= '+hex(target);
    else if(immediateOps[op+1])
      name=reg(a)+' '+immediateOps[op+1]+'= ['+hex(target)+'] ('+(2-(a&1))+')';
    else if(op===0xa6) name='BINDEC '+hex(decimalAddress(a))+' ['+hex(target)+']';
    else if(op===0x46) name='R'+(decimalAddress(a)/16-16)+' = +'+target;
    else if(op===1 && !(target&2)) name='IF R'+(decimalAddress(a)/16-16)+(target&1?' NOT':' IS')+' 0 GOTO '+hex(target&~3);
    else if(op===0x14 && c===255) name='COPY '+hex(decimalAddress(a))+' ← '+(b&15?hex(decimalAddress(b)):String(b>>4));
    else if(op===0xae) name='CLC '+base(b)+' '+base(c)+' '+(a+1);
    else if(op===0x44) name='['+hex(target)+'] = '+hex(a,2);
    else if(op===0x49) name='BINHEX ['+hex(target)+'] '+reg(a)+' ('+(a&1?2:4)+')';
    else if(op===0x4a) name='HEXBIN '+reg(a)+' ['+hex(target)+'] ('+(a&1?2:4)+')';
    else if(op===0xbb) name='SKIP ['+base(b)+'+'+hex(c,2)+'] = '+hex(a,2);
    else if(op===0xb5 || op===0xb7) name='IFB '+hex(a,2)+(op===0xb5?' OFF ':' ON ')+'['+base(b)+'+'+hex(c,2)+'] SKIP';
    else if(op===0xb9) name='['+base(b)+'+'+hex(c,2)+'] = '+hex(a,2);
    else if(op===0xb1 || op===0xb3) name=(op===0xb1?'SETON ':'SETOFF ')+hex(a,2)+' ['+base(b)+'+'+hex(c,2)+']';
    else if(op===0xbd) name='DUP ['+base(b)+'+'+hex(c,2)+'] '+(a+1);
    else if(op===0xb0 || op===0xb2) name=reg(a)+(op===0xb0?' += ':' -= ')+'['+base(b)+'+'+hex(c,2)+'] ('+(2-(a&1))+')';
    else if(op===0xa0 && !(b&1) && !(c&1)) name='SKIP WHILE '+reg(b)+' LE '+reg(c)+' STEP '+a;
    else if(op>=0x70 && op<=0x8f) {
      const store=op<0x80?b&1:b&128;
      const addr=op<0x80?reg(b)+'+'+hex(c,2):hex(target&32767);
      name=(store?'STORE ':'LOAD ')+'R'+(decimalAddress(a)/16-16)+' ['+addr+'] ('+((op&15)+1)+')';
    }
    else if(op===0xac && !(b&1) && !(c&1)) name='MVC '+reg(b)+' '+reg(c)+' '+(a+1);
    else if(op===0x16 && (a&15) && ((b&15) || (b===16 && c===16)))name='SR · spazi';
    else if((op===0x1d || op===0x1e) && (a&15) && (b&15))name=(op===0x1d?'SLS ':'SRS ')+hex(decimalAddress(a));
    else if(op===0x1b && (a&15))name='ZONE '+hex(decimalAddress(a));
    else if(op===0x1a) name='MOFF '+hex(decimalAddress(a)+(c&15))+' ← '+hex(decimalAddress(b)+15-(c>>4))+' ('+((c>>4)+1)+')';
    else if(op===0x52 && a>=128) name=(b&1?'TBRL ':'TBRD ')+hex(a,2)+' '+reg(b)+' → '+hex(decimalAddress(c));
    else if (op===0x98) name=reg(a)+' = ['+hex(target)+'] ('+(2-(a&1))+')';
    else if (op===0x99 && !(a&1)) name=reg(a)+' = '+hex(target);
    else if (op===0xa1 && shiftCount(a)<=shiftWidth(a))
      name=['SL','RL','SR','RR'][a>>6]+' ['+hex(target)+'] '+shiftCount(a)+' ('+shiftWidth(a)+' bit)';
    else if (op===0xb8) name=reg(a)+' = ['+base(b)+'+'+hex(c,2)+'] ('+(2-(a&1))+')';
    else if (op===0xa2 || op===0xa3)
      name='['+(op===0xa2?hex(target):base(b)+'+'+hex(c,2))+'] = '+reg(a)+' ('+(2-(a&1))+')';
    else throw Error('Istruzione non supportata a '+this.location()+': '+bytes+
                     (prefix?' (INXEQ → '+[op,a,b,c].map(x=>hex(x,2)).join('')+')':''));
    return {op,a,b,c,target,relative,name:prefix+name,bytes,indirect:!!prefix};
  }
  step() {
    if (this.stop) return;
    const {op,a,b,c,target,relative,name} = this.inspect();
    let next = this.pc+4;
    let common=this.inCommon;
    if(op===0x2e && target) {
      this.request=this.loadRequest(target,a);
      this.stop='LOAD '+this.request.name+' · '+this.request.device;
      next=this.pc;
    } else if(op===0xe3 || op===0x23) {
      // The runtime can issue the identical E3 twice in succession.
      // Only the first one unlinks the IOB in this read-only model.
      const last=this.lastClose;
      if(this.editor && op===0x23 && a===0x51 && !this.files.has(1)){
        // Initial CLOSE before the first prompt. No file to flush.
        this.lastClose=null;
      }else if(op===0xe3 && last?.a===a && last.count===this.count && !this.files.has(a&15)){
        this.lastClose=null;
      }else{
        this.closeReadOnly(a&15);
        this.lastClose=op===0xe3?{a,count:this.count+1}:null;
      }
    } else if(op===0x30 && !(a&128) && c===8 && this.files.get(a&15)?.printer) {
      const file=this.files.get(a&15),printer=this.printers.get(file.physical);
      const start=this.words.getUint16(file.i+12),size=this.words.getUint16(file.i+0x1c);
      check(start>=512 && size>0 && size<=256 && start+size<=this.memory.length,'Buffer stampante non valido.');
      printer.write(this.memory.subarray(start,start+size));
      this.lastAccess=file.name+' · '+printer.records+' record';
    } else if([0x30,0x31,0x35].includes(op) && this.disk && this.floppyTarget(op,a,b,c)){
      this.writeFloppy(this.files.get(a&15),op,a,b);
    } else if((op===0x30 || op===0x31) && this.claimIndexTarget(a,b,c)){
      this.writeClaimIndex(this.files.get(a),op===0x31);
    } else if(op===0x30 || op===0x31) {
      const update=op===0x30 && this.printUpdate(a,b,c);
      if(update)this.savePrintUpdate(update);
      else {this.stop=name;next=this.pc;}
    } else if(op===0x3c) {
      const start=this.br(a>>1),length=this.br(c>>1);
      if(b===255){
        // GA21-9353-1 p. 234. Without an edit format, blank the buffer.
        check(start+length<=this.memory.length,'WRBF fuori partizione.');
        this.memory.fill(64,start,start+length);
      }else if(b<128){
        const out=this.memory.slice(start);
        const n=this.localFormat(start,b,out);
        this.memory.set(out.subarray(0,n),start);
      }else this.formatBuffer(start,b,c===255?null:length);
    } else if(op===0x21) {
      this.localFormat(this.br(a>>1),b);
    } else if(op===0x2d) {
      // Single foreground partition. Yielding its slice resumes here.
    } else if(op===0x22 && this.disk) {
      this.openPointer(a,b,c);
    } else if(op===0x24) {
      this.startSearch(a,c);
    } else if(op===0x20) {
      next=this.startRead(a,b,c)??next;
    } else if(op===0x2b) {
      this.searchResource(a&15,c);
    } else if(op===0x26) {
      const file=this.files.get(a&15);
      check(file,'POSN senza archivio aperto.');
      this.words.setUint16(file.i+0x68,(a&128)?file.entry.size/file.entry.length+1:0);
      file.buffer=null;
      file.previousBuffer=null;
    } else if(op===0xab) {
      const dividend=this.br(a>>1), divisor=this.words.getUint16(target);
      check(divisor,'Divisione binaria per zero.');
      this.words.setUint16(256+(a&254),Math.floor(dividend/divisor));
      if(a&1)this.words.setUint16(257+a,dividend%divisor);
    } else if(op===0x22) {
      this.stop=name+' · I/O non implementato';
      next=this.pc;
    } else if(op===0xcf && a===64) {
      // Stop at the common-area prompt instead of interpreting it as an
      // application form. The panel can restart the foreground program.
      this.jobEnded=true;
      this.stop=name;
      next=this.pc;
    } else if(op===0xcf || op===0xff) {
      this.commandEntry=null;
      this.previewFormat(b);
      this.stop=name;
      // A format without manual fields posts record advance automatically.
      if(!this.form.fields.length && !this.form.readOnlyPage && !this.form.previewOnly && this.disk)this.submit([]);
      next=this.pc;
    } else if(op===0xc4) {
      // Single idle terminal, no pending errors, ENTR or other partitions.
      this.attached=true;
      this.memory[9]|=64;
      this.statusLine[0]=240+this.memory[0x23];
      next+=4;
    } else if((op===0xc7 || op===0xf7) && a===5) {
      // CNENTR (GA21-9353-1 p. 315). With no active ENTR this is a no-op.
      if(this.memory[0x88]===0xcf){
        this.memory[0x88]=0;
        this.commandEntry=null;
        this.forwardExit=null;
      }
    } else if(op===0xc7 && a===9) {
      const addr=this.br(b>>1);
      check(!this.br(c>>1) && addr>=512 && addr+2<=this.memory.length,'KACCPT non gestito.');
      this.accept=addr;this.stop=name;next=this.pc;
    } else if(op===0xc7 || op===0xf7) {
      if(a===17){
        if((this.br(b>>1)&255)===42){this.statusLine.fill(64);this.statusNative.fill(0);}
        else {this.video.fill(64);this.native.fill(0);}
        this.writes++;
      }
      else if(a===8)this.screenPosition=this.br(b>>1);
      else this.showStatus=a===13;
    } else if (op===0xca) {
      const length = this.br(a>>1)+1, src = this.br(b>>1), rc = this.br(c>>1);
      const row = rc>>8, col = rc&255, start = (row?row-1:0)*80+col-1;
      const video=row?this.video:this.statusLine, native=row?this.native:this.statusNative;
      check(col>=1 && col<=80 && start+length<=video.length && src+length<=this.memory.length,
            'CRTMM fuori dai limiti del profilo.');
      video.set(this.memory.subarray(src,src+length),start);
      native.fill((c&1)^1,start,start+length);
      this.writes++;
    } else if(op===8) {
      const index=this.br(a>>1);
      const table=common?new DataView(this.common.buffer,this.common.byteOffset,this.common.length):this.words;
      next=a&1?table.getUint16(target+2*index):target+index;
      this.codeAt(next,common);
    } else if (op===11 && (a || target!==0x141 || this.common)) {
      // GA21-9353-1, pp. 170–173. CALLTB indexes two-byte entries.
      const sp=this.br(18), index=a?this.br(a>>1):0;
      check(sp>=0x200 && sp+2<=this.memory.length,'Stack BR18 fuori partizione.');
      if(a&1) check(target+2*index+2<=this.memory.length,'Tabella fuori partizione.');
      const dest=(a&1)?this.words.getUint16(target+2*index):target;
      const area=dest&3;
      check(area!==3 && (!area || this.common),'Area CALL non disponibile: '+hex(dest));
      if(area) common=area===1;
      const addr=(dest&~3)+(a&1?0:index);
      this.codeAt(addr,common);
      const ret=next+(this.inCommon?0:this.base&65535);
      check(ret<65536,'Ritorno fuori pagina.');
      this.words.setUint16(sp,ret | (common===this.inCommon?0:this.inCommon?1:2));
      this.words.setUint16(0x124,sp+2);
      next=addr;
    } else if(op===12 && target) {
      // GA21-9353-1 pp. 172–173. ENABLE branches in the current area.
      // Without POP, a later RETURN can still use the saved address.
      next=target&~3;
      this.codeAt(next,common);
      if(!(target&1)){
        const sp=this.br(18)-2;
        check(sp>=0x200 && sp+2<=this.memory.length,'Stack BR18 non valido.');
        this.words.setUint16(0x124,sp);
        if(sp===this.keyboardReturn)this.keyboardReturn=null;
      }
      this.memory[0x80]&=254;
    } else if(op===12 || op===0xcd || op===0xfd) {
      const sp=this.br(18)-2;
      if(a&1)check(this.keyboardReturn!==null && sp>=this.keyboardReturn,name+' senza stato tastiera.');
      check(sp>=0x200 && sp+2<=this.memory.length,'Stack BR18 non valido.');
      const ret=this.words.getUint16(sp),area=ret&3;
      check(area!==3 && (!area || this.common),'Area RETURN non disponibile.');
      if(area) common=area===1;
      // RETURN / RETEXT add the optional index to the saved return address.
      next=(ret&~3)-(common?0:this.base&65535)+(a>1?this.br(a>>1):0);
      this.codeAt(next,common);
      if((op===0xcd || op===0xfd) && sp===this.keyboardReturn && this.forwardExit){
        // SC21-7790-1 pp. 202, 204, 310. The single manual field is
        // complete. Its trailing format was rendered by previewFormat.
        // Pop the RG frame, then issue record advance at the same depth.
        const {at,end}=this.forwardExit;
        check(!common && this.memory[0x88]===0xcf && this.words.getUint16(0x89)===at &&
              !(this.memory[0x10d]&8),'Ripresa RG non disponibile.');
        next=this.keyboardEvent(6,sp,next,'RESMXT');
        this.words.setUint16(0x89,end);
        this.memory[0x88]=0;
        this.forwardExit=null;
      }else{
        this.words.setUint16(0x124,sp);
        if(a&1)this.memory[0x80]&=254;
        if(sp===this.keyboardReturn)this.keyboardReturn=null;
      }
    } else if(op===0x25) {
      const io=0x40+4*(a&15), bit=a>>4;
      const iob=this.memory[io+2]*256+(this.memory[io+3]&128);
      check(iob>=0x200,'IOB non disponibile.');
      const status=this.words.getUint8(iob+(bit>=8?0x13:0));
      if(Boolean(status&(128>>(bit&7)))!==Boolean(target&1))next=target&~3;
    } else if(op===0x36) {
      // A command that returns without CNENTR leaves the original ENTR
      // pending. Resume exactly that entry, not an unrelated WAIT.
      if(!common && this.commandEntry?.at===this.pc-4 && this.keyboardReturn===null &&
         this.memory[0x88]===0xcf){
        this.form=this.commandEntry.form;
        next=this.commandEntry.at;
        this.commandEntry=null;
        this.stop='CMD non gestito dal programma · ENTR ancora attivo';
        this.writes++;
      }else check(!this.memory[0x88] && this.keyboardReturn===null,'WAIT con I/O ancora attivo.');
    } else if(op===0x4e || op===0x4c) {
      if((this.words.getUint8(target)===a)===(op===0x4e))next+=4;
    } else if(op===0x12 || op===0x17) {
      const width=op===0x17?16:32;
      const dividend=this.decimal(b,width),divisor=this.decimal(c);
      if(!divisor)this.memory[0x10f]|=0x88;
      else {
        this.storeDecimal(b,dividend%divisor,width);
        this.storeDecimal(a,dividend/divisor);
      }
    } else if(op>=0x60 && op<=0x67) {
      let diff;
      if(op<0x64){
        const chars=code=>{
          if(!(code&15))return new Uint8Array(16).fill(64).fill(240+(code>>4),15);
          const pos=decimalAddress(code);
          check(pos+16<=this.memory.length,'Confronto oltre la partizione.');
          return this.memory.subarray(pos,pos+16);
        };
        const left=chars(a),right=chars(b);
        diff=0;
        for(let i=0;i<16 && !diff;i++)diff=left[i]-right[i];
      } else diff=this.decimal(a)-this.decimal(b);
      if([!!diff,diff>0,!diff,diff>=0][op&3])next=relative;
    } else if(op===0x18) {
      const product=this.decimal(b)*this.decimal(c);
      this.storeDecimal(a,product);
      if(product>=10n**16n || product<=-(10n**16n))this.memory[0x10f]|=16;
    } else if(op===0x10 || op===0x11) {
      // SC21-7790-1 p. 141 leaves arithmetic on nonnumeric bytes undefined.
      // In read-only inspection, permit a lone 3A fill byte in a one-byte
      // flag test (subtract 1 or compare a digit, then branch on zero).
      const test=this.disk && op===0x11 && this.memory[this.pc+4]===1 && this.memory[this.pc+5]===a;
      const lone=(code,byte)=>{
        const src=decimalAddress(code);
        return (code&15) && this.memory[src+15]===byte && this.memory.subarray(src,src+15).every(x=>x===64);
      };
      const flag=test && c===0x10 && lone(b,0x3a);
      const other=test && lone(c,0x3a) && this.memory[decimalAddress(b)+15]>=240 &&
        this.memory[decimalAddress(b)+15]<=249 && lone(b,this.memory[decimalAddress(b)+15]);
      if(flag || other)this.numericWarning='Flag non numerico 3A a '+this.location()+' · interpretazione sperimentale';
      // The historical print program tests the sign of a formatted
      // amount. Keep the source field intact and flag the interpretation.
      let amount=null;
      if(((this.claims===7 && this.pc===0x181c) || (this.claims===9 && this.pc===0x13d0)) &&
         op===17 && a===0xf1 && !b && c===0xe1){
        const raw=decodeText(this.memory.slice(decimalAddress(c)+5,decimalAddress(c)+16));
        if(/^\d{7}\.\d{3}$/.test(raw)){
          amount=BigInt(raw.replace('.',''));
          this.numericWarning='Punto interpretato come separatore delle migliaia. Verificare gli importi.';
        }
      }
      const left=flag?10n:this.decimal(b),right=amount??(other?10n:this.decimal(c));
      this.storeDecimal(a,op===16?left+right:left-right);
    } else if(op===5) {
      const neg=(this.words.getUint8(decimalAddress(a)+15)&240)===208;
      if(neg!==Boolean(target&1))next=target&~3;
    } else if(op===0xa7) {
      const v=this.decimal(a);
      this.words.setUint16(target,Number(v&65535n));
      if(v<0n || v>65535n)this.memory[0x10f]|=8;
    } else if(op===0xaa) {
      this.words.setUint16(256+a,this.br(a>>1)*this.words.getUint16(target));
    } else if(op===4 || op===7) {
      const pos=256+(a>>3), mask=128>>(a&7);
      if(Boolean(this.memory[pos]&mask)!==Boolean(target&1)) next=target&~3;
      if(op===4)this.memory[pos]&=~mask;
    } else if(op===0x42) {
      if((this.memory[256+a]&b)===c)next+=4;
    } else if(op>=0x6c && op<=0x6f) {
      const x=this.br(a>>1),y=this.br(b>>1);
      if([x!==y,x>y,x===y,x>=y][op-0x6c])next=relative;
    } else if(op>=0x68 && op<=0x6b) {
      const x=this.br(a>>1)&255;
      if([x!==b,a&1?x<b:x>b,x===b,a&1?x<=b:x>=b][op-0x68])next=relative;
    } else if(op>=0x94 && op<=0x97) {
      // GA21-9353-1 pp. 279–281. The result spans two consecutive BRs.
      const dest=256+(a&254),x=this.words.getUint32(dest);
      const y=op&1?target:a&1?this.words.getUint8(target):this.words.getUint16(target);
      this.words.setUint32(dest,op&2?x-y:x+y);
    } else if(immediateOps[op|1]) {
      const x=this.br(a>>1);
      const y=op&1?target:a&1?this.words.getUint8(target):this.words.getUint16(target);
      const result={0x91:x+y,0x93:x-y,0x9b:x&y,0x9d:x|y,0x9f:x^y};
      this.words.setUint16(256+(a&254),result[op|1]);
    } else if(op===1 || op===0x14) {
      const dest=decimalAddress(a),from=decimalAddress(b);
      check(dest>=256 && dest+16<=this.memory.length,'Registro decimale fuori partizione.');
      if(op===1) {
        const zero=this.memory.subarray(dest,dest+16).every(v=>v===240 || v===64);
        if(zero!==Boolean(target&1))next=target&~3;
      } else if(b&15) {
        check(from+16<=this.memory.length,'Origine COPY fuori partizione.');
        this.memory.copyWithin(dest,from,from+16);
      } else {
        check((b>>4)<=9,'Costante COPY non valida.');
        this.memory.fill(64,dest,dest+15);
        this.memory[dest+15]=240+(b>>4);
      }
    } else if(op===0xa6 || op===0x46) {
      const dest=decimalAddress(a);
      check(dest>=256 && dest+16<=this.memory.length,'BINDEC fuori partizione.');
      let value=op===0xa6?this.words.getUint16(target):target;
      for(let i=15;i>=0;i--){
        this.memory[dest+i]=240+value%10;
        value=Math.floor(value/10);
      }
    } else if(op===0xae) {
      const x=this.indexed(b,0,a+1),y=this.indexed(c,0,a+1);
      let diff=0;
      for(let i=0;i<=a && !diff;i++)diff=x.data[x.offset+i]-y.data[y.offset+i];
      this.memory[268]=(this.memory[268]&248) | (diff>0?4:diff<0?2:1);
    } else if(op===0x44) {
      this.words.setUint8(target,a);
    } else if(op===0xa0) {
      this.words.setUint16(256+b,this.br(b>>1)+a);
      if(this.br(b>>1)<=this.br(c>>1))next+=4;
    } else if([0xb1,0xb3,0xbb,0xb5,0xb7,0xb9,0xbd].includes(op)) {
      const {data,offset}=this.indexed(b,c,op===0xbd?a+2:1);
      const v=data[offset];
      if(op===0xb1)data[offset]=v|a;
      else if(op===0xb3)data[offset]=v&~a;
      else if(op===0xb9)data[offset]=a;
      else if(op===0xbd)data.fill(v,offset+1,offset+a+2);
      else if(op===0xbb?v===a:(op===0xb5?~v:v)&a)next+=4;
    } else if(op===0x49) {
      const length=a&1?2:4;
      check(target+length<=this.memory.length,'BINHEX fuori partizione.');
      const digits=hex(this.br(a>>1),4).slice(-length);
      this.memory.set(Uint8Array.from(digits,ch=>CP037.indexOf(ch)),target);
    } else if(op===0x4a) {
      const length=a&1?2:4;
      check(target+length<=this.memory.length,'HEXBIN fuori partizione.');
      const digits=decodeText(this.memory.subarray(target,target+length));
      if(!/^[A-F0-9]+$/.test(digits))this.memory[256+14]|=1; // I119, leave BR unchanged
      else if(a&1)this.words.setUint8(256+a,parseInt(digits,16));
      else this.words.setUint16(256+a,parseInt(digits,16));
    } else if(op>=0x70 && op<=0x8f) {
      const store=op<0x80?b&1:b&128;
      const pos=op<0x80?this.br(b>>1)+c:target&32767;
      const len=(op&15)+1, reg=decimalAddress(a);
      check(reg>=256 && reg+16<=this.memory.length && pos+len<=this.memory.length,
            'Registro decimale o operando fuori partizione.');
      if(store)this.memory.copyWithin(pos,reg+16-len,reg+16);
      else {
        this.memory.fill(64,reg,reg+16);
        this.memory.copyWithin(reg+16-len,pos,pos+len);
      }
    } else if(op===0x16 || op===0x1d || op===0x1e) {
      // SLS shifts bytes, discarding the high positions and retaining the sign.
      const src=decimalAddress(b),dest=decimalAddress(a);
      const n=c&15?this.words.getUint8(decimalAddress(c)+15)&15:c>>4;
      check(src+16<=this.memory.length && dest+16<=this.memory.length,'Shift decimale fuori partizione.');
      const negative=(this.memory[src+15]&240)===208;
      if(op===0x16){
        if(b&15)this.memory.copyWithin(dest+n,src,src+16-n);
        this.memory.fill(64,dest,dest+((b&15)?n:16));
      }else if(op===0x1e){
        this.memory.copyWithin(dest+n,src,src+16-n);
        this.memory.fill(240,dest,dest+n);
      }else{
        this.memory.copyWithin(dest,src+n,src+16);
        this.memory.fill(240,dest+16-n,dest+16);
      }
      if(negative && n && op!==0x16)this.memory[dest+15]=208|(this.memory[dest+15]&15);
    } else if(op===0x1b) {
      const start=decimalAddress(a)+(c&15),end=start+(c>>4)+1;
      const zone=b&15?this.words.getUint8(decimalAddress(b)+15)&240:b;
      check(end<=this.memory.length,'ZONE oltre partizione.');
      for(let i=start;i<end;i++)this.memory[i]=(this.memory[i]&15)|zone;
    } else if(op===0xac || op===0x1a) {
      const len=op===0xac?a+1:(c>>4)+1;
      const to=op===0xac?this.br(b>>1):decimalAddress(a)+(c&15);
      const from=op===0xac?this.br(c>>1):decimalAddress(b)+16-len;
      check(to+len<=this.memory.length && from+len<=this.memory.length &&
            (op===0xac || (to>=256 && from>=256)),'Spostamento fuori area.');
      for(let i=0;i<len;i++)this.memory[to+i]=this.memory[from+i];
    } else if(op===0x52) {
      this.readGlobal(a,b,c);
    } else if(op===64 || op===65) {
      for(const n of [a,b,c]){
        if(n===255)break;
        const pos=256+(n>>3), mask=128>>(n&7);
        if(op===64)this.memory[pos]|=mask;
        else this.memory[pos]&=~mask;
      }
    } else if(op===0x98 || op===0x99) {
      const value=op===0x99?target:(a&1?this.words.getUint8(target):this.words.getUint16(target));
      this.words.setUint16(256+(a&254),value);
    } else if(op===0xa1) {
      const width=shiftWidth(a), n=shiftCount(a), right=a&128;
      check(target+width/8<=this.memory.length,'Shift binario fuori area.');
      const v=width===32?this.words.getUint32(target):
              width===16?this.words.getUint16(target):this.words.getUint8(target);
      // JavaScript masks a 32-bit shift count to zero. A full shift discards
      // every bit, whereas a full rotation restores them via wrap.
      const shift=n===width?0:right?v>>>n:v<<n;
      const wrap=right?v<<(width-n):v>>>(width-n);
      const result=shift | (a&64?wrap:0);
      if(width===32)this.words.setUint32(target,result);
      else if(width===16)this.words.setUint16(target,result);
      else this.words.setUint8(target,result);
    } else if(op===0xb8 || op===0xa3 || op===0xb0 || op===0xb2) {
      const size=2-(a&1), {data,offset,address}=this.indexed(b,c,size);
      const view=new DataView(data.buffer,data.byteOffset+offset,size);
      let value;
      if(op!==0xa3) {
        value=size===1?view.getUint8(0):view.getUint16(0);
        const x=this.br(a>>1);
        this.words.setUint16(256+(a&254),op===0xb8?value:op===0xb0?x+value:x-value);
      } else {
        value=this.br(a>>1);
        if(size===1){value&=255;view.setUint8(0,value);}
        else view.setUint16(0,value);
      }
      if(address!==undefined)
        this.lastAccess=this.location()+' · '+(op===0xa3?'scrittura':'lettura')+' ['+hex(address,5)+'] = '+hex(value,2*size);
    } else if(op===0xa2) {
      if(a&1)this.words.setUint8(target,this.br(a>>1));
      else this.words.setUint16(target,this.br(a>>1));
    } else if (op===3) {
      if ((this.br(a>>1)!==0) === Boolean(target&1)) next=target&0xfffc;
    } else if (op===6) {
      const value = (this.br(a>>1)-1)&65535;
      this.words.setUint16(256+a,value);
      if (value) next=target;
    } else if (op===0) next=target;
    else {
      this.stop=name;
      next=this.pc;
    }
    this.last=name;
    this.pc=next;
    this.inCommon=common;
    this.count++;
  }
  // Skip only iterations of a self-targeting DECR, preserving instruction count.
  run(budget) {
    while (budget>0 && !this.stop) {
      const {op,a,target,indirect}=this.inspect();
      if (op===6 && !indirect && this.pc===target) {
        const left=this.br(a>>1)||65536, n=Math.min(left,budget);
        this.last=this.inspect().name;
        this.words.setUint16(256+a,left-n);
        if (n===left) this.pc+=4;
        this.count+=n;
        budget-=n;
      } else {
        this.step();
        budget--;
      }
    }
  }
  // Attribute positions occupy one blank cell. Scan the refresh buffer
  // in address order, including across lines and after partial overwrites.
  cells() {
    let attr=32,statusAttr=32;
    const out=[];
    for (let i=0;i<this.video.length;i++) {
      const status=this.showStatus && i<80;
      const byte=status?this.statusLine[i]:this.video[i], native=!!(status?this.statusNative[i]:this.native[i]);
      const marker=byte>=32 && byte<=63;
      if (this.video[i]>=32 && this.video[i]<=63) attr=this.video[i];
      if (status && marker)statusAttr=byte;
      const active=status?statusAttr:attr, hidden=(active&7)===7;
      const char=marker || hidden?' ':glyph(byte,native);
      const over=native && ((byte>=16 && byte<=25) || byte===28);
      out.push({byte,native,marker,attr:active,char,over,hidden});
    }
    return out;
  }
  display() {
    const chars=this.cells().map(x=>x.char);
    const lines=[];
    for (let i=0;i<1920;i+=80) lines.push(chars.slice(i,i+80).join(''));
    return lines.join('\n');
  }
}

// Diskette 1 format 2, direct sector mapping, no remapped tracks.
function readIMD(raw) {
  let pos=raw.indexOf(26)+1;
  check(pos && String.fromCharCode(...raw.slice(0,3))==='IMD','Intestazione IMD assente.');
  function take(n) {
    check(pos+n<=raw.length,'Immagine IMD incompleta.');
    pos+=n;
    return raw.subarray(pos-n,pos);
  }
  const sectors=new Map();
  while (pos<raw.length) {
    const [mode,tr,head,count,size]=take(5);
    check(mode===0 && tr<77 && !head && count===(tr?15:26) && size===(tr?1:0),
          'Serve un IMD Diskette 1 formato 2, FM 500, senza rimappatura.');
    const len=128<<size;
    for (const id of take(count)) {
      const kind=take(1)[0], key=tr*32+id;
      check(id>=1 && id<=count && !sectors.has(key) && kind>=1 && kind<=4,
            'Settore duplicato, mancante o illeggibile.');
      const data=kind%2?take(len):new Uint8Array(len).fill(take(1)[0]);
      sectors.set(key,kind<=2?data:null);
    }
  }
  check(sectors.size===1166 && decodeText(sectors.get(7)||[]).startsWith('VOL1'),'Volume incompleto.');
  const result=new Map();
  for(let id=8;id<=26;id++) {
    const label=decodeText(sectors.get(id)||[]);
    if(!label.startsWith('HDR1')) continue;
    const name=label.slice(5,22).trim();
    const addr = i => {
      const s=label.slice(i,i+5), t=Number(s.slice(0,2)), r=Number(s.slice(3));
      check(/^\d\d0\d\d$/.test(s) && t>=1 && t<=76 && r>=1 && r<=15,'Indirizzo non valido.');
      return (t-1)*15+r-1;
    };
    const first=addr(28), end=addr(74);
    if(end-first!==5 || addr(34)<end-1 || label.slice(22,27).trim()!=='256') continue;
    check(/^[A-Z][A-Z0-9]{0,7}$/.test(name) && !result.has(name),'Nome non valido o duplicato.');
    const obj=new Uint8Array(1280);
    for(let i=first;i<end;i++) {
      const data=sectors.get((1+Math.floor(i/15))*32+1+i%15);
      check(data,'Settore dati cancellato.');
      obj.set(data,(i-first)*256);
    }
    result.set(name,obj);
  }
  check(result.size,'Nessun programma di laboratorio trovato.');
  return result;
}

function loadForeground(programs,name,device,partition) {
  name=name.trim().toUpperCase();
  check(device.trim()==='4000','È disponibile solo il dispositivo 4000.');
  check(!partition.trim(),'Per il foreground lascia vuota la partizione.');
  check(programs.has(name),'Programma assente su 4000. Controlla il nome.');
  return new CPU5288(programs.get(name));
}
