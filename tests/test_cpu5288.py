import base64
import shutil
import subprocess
import unittest

from build5288 import ROOT, bundle
from floppy import build_image, program
from recover5288 import supplement
from service5288 import listing, viewer


@unittest.skipUnless(shutil.which('node'), 'Node.js required for CPU tests')
class CPUTest(unittest.TestCase):
    def run_js(self, test):
        script = "const assert=require('node:assert/strict');\n"+bundle()+"""
        const obj=n=>Uint8Array.from(Buffer.from(bundled[n],'base64'));
        const start=n=>new CPU5288(obj(n));
        function system(){
          const ipl=new Uint8Array(65536), parts=new Uint8Array(256);
          ipl.set([0,128,0,1]);
          for(let n=1;n<8;n++)ipl[4*n+2]=255;
          ipl.set([0,0,3,0],0x140);
          parts.set(Array.from('SYSIPL  ',ch=>CP037.indexOf(ch)));
          parts[8]=23;
          parts.set([129,129,5,1,21],0x13);
          parts.set([24,80],0xda);
          return {ipl,parts};
        }
        function configured(code){
          const {ipl,parts}=system(), bytes=obj('UNO');
          bytes.set([1,21],22);bytes.set(code,768);
          return new CPU5288(bytes,true,foregroundProfile(ipl,parts));
        }
        """+test
        subprocess.run(['node'], input=script, text=True, check=True, timeout=15)

    def test_service_paging_read_only(self):
        obj = base64.b64encode(viewer('TEST', 'SAMPLE', 19, '')).decode()
        self.run_js("const service=Buffer.from('"+obj+"','base64');"+"""
        (async()=>{
          const {ipl,parts}=system();parts[8]=31;
          const c=new CPU5288(service,true,foregroundProfile(ipl,parts),'4000');
          const data=Uint8Array.from(Array.from({length:15},(_,j)=>
            ('ROW '+(j+1)).padEnd(19)).join(''),x=>CP037.indexOf(x));
          const entry={length:19,position:9,size:data.length,first:129,last:130,
            label:new Uint8Array(128).fill(64)};
          c.disk={entries:new Map([['SAMPLE',entry]]),read:async(_,s,n)=>data.slice(s,s+n)};
          async function run(value){
            if(value)c.submit([value]);
            for(let i=0;i<500&&!c.stop;i++){
              c.step();if(c.pending)await c.finishRead();
            }
            assert.match(c.stop,/ENTR/);
          }
          await run();assert.match(c.display(),/ROW 13/);
          assert.equal(c.words.getUint16(0x554),1);
          await run('14');assert.match(c.display(),/ROW 15/);
          assert.equal(c.words.getUint16(0x554),14);
          await run('16');assert.match(c.display(),/FUORI INTERVALLO/);
          await run('1');assert.doesNotMatch(c.display(),/FUORI INTERVALLO/);
          assert.equal(c.ramWrites,0);assert.equal(c.overlay.size,0);
        })().catch(err=>{console.error(err);process.exitCode=1;});
        """)

    def test_service_listing_choice_and_inclusive_range(self):
        obj = base64.b64encode(listing()).decode()
        self.run_js("const service=Buffer.from('"+obj+"','base64');"+"""
        (async()=>{
          const {ipl,parts}=system();parts[8]=31;
          const c=new CPU5288(service,true,foregroundProfile(ipl,parts),'4000');
          const make=length=>({length,position:8,size:length*60,first:129,last:134,
                             label:new Uint8Array(128).fill(64)});
          c.disk={entries:new Map([['TAB0314',make(19)],['TAB0508',make(15)]]),
                  read:async(name,s,n)=>new Uint8Array(n).fill(name==='TAB0508'?0xc2:0xc1)};
          async function run(values){
            if(values)c.submit(values);
            for(let i=0;i<2000&&!c.stop;i++){
              c.step();if(c.pending)await c.finishRead();
            }
            assert.match(c.stop,/ENTR/);
          }
          await run();const pages=c.printers.get('8000').pages;
          await run(['1','10','9']);await run(['2','1','61']);
          assert.equal(pages.length,0);
          await run(['2','10','60']);assert.equal(pages.length,2);
          assert.match(pages[0][0],/TAB0508/);assert.match(pages[0][2],/0010 +B{15}/);
          assert.match(pages[1][2],/0060 +B{15}/);
          assert.equal(c.ramWrites,0);
        })().catch(err=>{console.error(err);process.exitCode=1;});
        """)

    def test_video(self):
        self.run_js("""
        const c=start('CIAO');
        c.step();
        assert.equal(c.display().split('\\n')[1].trimEnd(),' '+decodeText(obj('CIAO').slice(512,533)));
        assert.equal(c.pc,0x304);
        c.run(65534);
        assert.equal(c.br(99),1);
        c.step();
        assert.equal(c.pc,0x308);
        c.step();
        assert.equal(c.stop,'LOAD');
        const s=start('SHOW');
        s.run(70000);
        assert.equal(s.writes,7);
        assert.equal(s.count,65543);
        assert.equal(s.display().split('\\n').filter(x=>x.trim()).length,7);
        """)

    def test_wrap_and_four_passes(self):
        self.run_js("""
        const c=start('ORBITA');
        const frames=[];
        while(!c.stop && c.count<1400000){
          const {op,a,target}=c.inspect();
          if(op===6 && c.pc===target) c.run(c.br(a>>1)||65536);
          else {
            c.step();
            if(op===202 && c.writes>2) frames.push(c.display());
          }
        }
        assert.equal(frames.length,20);
        assert.equal(new Set(frames).size,5);
        assert.equal(c.count,1310742);
        assert.equal(c.br(112),0);
        const fast=start('ORBITA');
        fast.run(1400000);
        assert.equal(fast.display(),c.display());
        assert.equal(fast.count,c.count);
        assert.equal(fast.stop,'LOAD');
        """)

    def test_stops_and_invalid(self):
        self.run_js("""
        for(const n of ['UNO','DUE','VIAIBM']){
          const c=start(n);c.run(70000);
          assert.equal(c.stop,n==='VIAIBM'?'CALL CFLOAD01':'LOAD');
        }
        const c=start('CIAO');
        c.memory.set([0,0,3,4],0x300);c.step();assert.equal(c.pc,0x304);
        c.memory[0x304]=255;assert.throws(()=>c.step(),/non supportata/);
        const d=start('CIAO');d.memory[0x303]&=254;
        d.step();assert.equal(d.native[81],1);
        """)

    def test_attributes(self):
        self.run_js("""
        const a=start('ATTRIB');a.run(70000);
        assert.equal(a.stop,'LOAD');assert.equal(a.writes,12);
        const cells=a.cells();
        for(let i=0;i<32;i++){
          const k=(4+(i>>2))*80+4+(i%4)*8;
          assert.equal(cells[k+2].marker,true);
          assert.equal(cells[k+3].attr,32+i);
          assert.equal(cells[k+3].char,(i&7)===7?' ':'A');
          assert.equal(cells[k+7].attr,32);
        }
        assert.equal(cells[13*80+14].char,'█');
        assert.equal(cells[15*80+15].attr,33);
        """)

    def test_native_video(self):
        self.run_js("""
        const c=start('CHARSET');c.run(70000);
        assert.equal(c.stop,'LOAD');assert.equal(c.writes,35);
        const cells=c.cells();
        for(let b=0;b<256;b++){
          const x=cells[(3+(b>>4))*80+11+(b%16)];
          assert.equal(x.native,true);assert.equal(x.byte,b);
        }
        assert.equal(cells[4*80+26].char,'█');
        assert.equal(cells[7*80].attr,63);
        assert.equal(cells[7*80+7].attr,32);
        assert.equal(cells[15*80+12].char,'A');
        """)

    def test_branch(self):
        self.run_js("""
        for(const value of [0,1,65535]) for(const flag of [0,1]){
          const c=start('CIAO');
          c.words.setUint16(0x1c0,value);
          c.memory.set([3,192,3,8+flag],0x300);
          c.step();
          assert.equal(c.pc,Boolean(value)===Boolean(flag)?0x308:0x304);
          assert.equal(c.br(96),value);
        }
        """)

    def test_call_table_and_return(self):
        self.run_js("""
        const bytes=obj('UNO');
        bytes[22]=1;bytes[23]=21;
        bytes.set([11,71,0,166],768);
        bytes.set([0,2],326);
        bytes.set([3,16],170);
        bytes.set([12,0,0,0],784);
        const c=new CPU5288(bytes,true),sp=c.br(18);
        c.step();assert.equal(c.pc,784);
        assert.equal(c.br(18),sp+2);
        assert.equal(c.words.getUint16(sp),772);
        c.step();assert.equal(c.pc,772);assert.equal(c.br(18),sp);
        assert.equal(bytes[sp],0);
        c.memory.set([11,0,3,16],772);
        c.step();assert.equal(c.pc,784);
        c.step();assert.equal(c.pc,776);
        """)

    def test_storage_and_indicators(self):
        self.run_js("""
        const c=start('UNO');
        c.memory.set([0x99,80,0x04,0, 0x99,82,0x80,1,
          0xa3,82,80,6, 0x98,85,4,7, 0xa1,0x10,4,6, 0xb8,86,80,6,
          0x40,2,255,1, 0x41,2,255,255, 0xb8,87,81,6],768);
        c.run(7);assert.equal(c.br(42),1);assert.equal(c.br(43),2);
        assert.equal(c.memory[256],32);c.step();assert.equal(c.memory[256],0);
        assert.throws(()=>c.step(),/20 bit/);assert.equal(c.count,8);
        """)

    def test_binary_shift_rotate_all_counts(self):
        self.run_js("""
        const c=configured([0xa1,0x60,4,1]);
        const addr=0x401; // Labeled areas need not be word-aligned.
        // Independent reference: shift one bit at a time in a fixed-width string.
        for(const [width,mode] of [[8,0],[16,16],[32,32]]){
          const end=addr+width/8;
          for(const [kind,mnemonic] of ['SL','RL','SR','RR'].entries()){
            const bits='10010111001101011001100010100111'.slice(0,width);
            let expected=bits;
            for(let n=1;n<=width;n++){
              const edge=kind&1 ? (kind&2 ? expected.at(-1) : expected[0]) : '0';
              expected=kind&2 ? edge+expected.slice(0,-1) : expected.slice(1)+edge;
              c.pc=0x300;
              c.memory[0x301]=(kind<<6)|mode|(n-1);
              c.memory[addr-1]=0x55;c.memory[end]=0xaa;
              for(let i=0;i<width;i+=8)c.memory[addr+i/8]=parseInt(bits.slice(i,i+8),2);
              const label=c.inspect().name;
              assert.equal(label,mnemonic+' [0401] '+n+' ('+width+' bit)');
              c.step();
              const result=Array.from(c.memory.slice(addr,end),x=>x.toString(2).padStart(8,'0')).join('');
              assert.equal(result,expected,label);
              assert.equal(c.memory[addr-1],0x55);assert.equal(c.memory[end],0xaa);
              assert.equal(c.pc,0x304);assert.equal(c.stop,'');
            }
          }
        }
        assert.equal(c.count,224);
        """)

    def test_binary_shift_rejects_invalid_count_and_range(self):
        self.run_js("""
        const c=configured([0xa1,8,4,0]);
        assert.throws(()=>c.step(),/non supportata/);
        const end=c.memory.length;
        c.memory.set([0xa1,0x60,(end-3)>>8,(end-3)&255],0x300);
        c.memory.fill(0x81,end-3);
        assert.throws(()=>c.step(),/fuori area/);
        assert.deepEqual([...c.memory.slice(-3)],[0x81,0x81,0x81]);
        assert.equal(c.count,0);assert.equal(c.pc,0x300);
        """)

    def test_foreground_profile(self):
        self.run_js("""
        const {ipl,parts}=system(), profile=foregroundProfile(ipl,parts);
        assert.equal(profile.base,65536);assert.equal(profile.size,6144);
        assert.throws(()=>foregroundProfile(ipl.slice(0,512),parts));
        parts[0x14]=2;
        assert.throws(()=>foregroundProfile(ipl,parts),/incoerente/);
        parts[0x14]=1;parts[0xda]=12;
        assert.throws(()=>foregroundProfile(ipl,parts),/24/);
        parts[0xda]=24;ipl[2]=250;
        assert.throws(()=>foregroundProfile(ipl,parts));
        const c=configured([]);
        assert.equal(c.memory[8],23);assert.equal(c.memory[0x23],0);
        assert.equal(c.words.getUint16(0xda),0x1850);
        """)

    def test_external_address_and_aliases(self):
        self.run_js("""
        const c=configured([0xb8,123,123,2, 0xa3,100,123,2, 0xb8,104,123,2,
          0xb8,104,123,2]);
        c.common[2]=0x35;
        c.words.setUint16(0x178,0xfff0);
        assert.ok(c.inspect().name.includes('BR60(4)'));
        c.step();assert.equal(c.br(61),0x35);
        c.words.setUint16(0x178,0x101);
        c.words.setUint16(0x17a,0x410);
        c.words.setUint16(0x164,0xcafe);
        c.step();assert.equal(c.words.getUint16(0x412),0xcafe);
        c.step();assert.equal(c.br(52),0xcafe);
        c.words.setUint16(0x17a,0x17fd);
        assert.throws(()=>c.step(),/non mappata/);
        assert.equal(c.count,3);assert.equal(c.br(52),0xcafe);
        """)

    def test_common_stack_and_global_table(self):
        self.run_js("""
        const c=configured([11,0,1,65, 0x2e,0,0,0]),sp=c.br(18);
        c.common.set([11,0,2,0, 12,0,0,0],0x300);
        c.common.set([0x52,128,89,0x41, 12,0,0,0],0x200);
        c.common.set([4,0],0xf9);
        c.common.set([16,0,5,0,0,2,1,0,0,2],0x400);
        c.common.set([0,1,0x12,0x34],0x500);
        c.step();assert.equal(c.location(),'CFA 0140');
        assert.equal(c.words.getUint16(sp),0x306);
        c.run(5);assert.equal(c.location(),'0304');
        assert.equal(c.br(18),sp);assert.equal(c.br(44),2);
        assert.equal(c.words.getUint16(0x14e),0x1234);
        """)

    def test_entr_indirect_preview(self):
        self.run_js("""
        const c=configured([0xc4,0,0,0, 255,0,0,0, 0x99,80,0,2, 0xa5,80,3,33]);
        c.memory.set([0xcf,0,0,0],0x320);
        c.words.setUint16(0xf9,0x340);c.words.setUint16(0x344,0x380);
        c.words.setUint16(0x8d,0x360);c.words.setUint16(0x362,0x410);
        c.memory.set([0xc1,0xc2],0x410);
        c.memory.set([255,15,0xd2,15,0x41,127,1,128,14,0xa1,7,1,129,
                      15,0x51,128,11,128,15,0xe3],0x380);
        c.run(10);assert.equal(c.count,3);
        assert.equal(c.memory[0x322],0);
        assert.equal(c.form.index,2);assert.equal(c.form.count,1);
        assert.equal(c.cells()[210].char,'A');assert.equal(c.cells()[210].attr,33);
        assert.deepEqual(c.form.fields,[{pos:211,n:1,type:11,offset:0}]);
        assert.match(c.stop,/ENTR/);
        const prev=c.display();
        c.memory[0x388]=0x08;
        assert.throws(()=>c.previewFormat(2),/Gruppo/);
        assert.equal(c.display(),prev);
        """)

    def test_blank_without_format(self):
        self.run_js("""
        const c=configured([0x3c,80,255,82,0x3c,80,255,82]);
        c.words.setUint16(0x150,0x400);c.words.setUint16(0x152,8);
        c.memory.fill(0xc1,0x400,0x409);c.step();
        assert.ok(c.memory.slice(0x400,0x408).every(x=>x===64));
        assert.equal(c.memory[0x408],0xc1);
        c.words.setUint16(0x150,c.memory.length-1);
        assert.throws(()=>c.step(),/WRBF fuori/);
        """)

    def test_forward_rg_masked_field(self):
        self.run_js("""
        const c=configured([0xc4,0,0,0,255,0,0,0,0xcf,0,0,0,0x36,0,0,0,0x2e,0,0,0]);
        c.words.setUint16(0xf9,0x340);c.words.setUint16(0x340,0x380);
        c.memory.set([255,15,0xd2,14,0xa7,0x41,134,14,0xa0,15,0xe3],0x380);
        c.words.setUint16(0xac,0x410);c.words.setUint16(0x90,0x3a0);
        c.memory[0x92]=128;c.words.setUint16(0x124,0x500);
        c.memory.set([0xf7,5,0,0,12,1,0,0],0x3a0);
        c.run(8);const pos=c.form.fields[0].pos;
        assert.equal(c.cells()[pos].hidden,true);
        const video=c.video.slice();c.submit(['DEMO']);
        assert.deepEqual(c.video,video);assert.equal(c.br(23),4);
        assert.equal(c.words.getUint16(0x89),0x387);
        assert.equal(decodeText(c.memory.slice(0x410,0x417)),'DEMO   ');
        c.run(8);assert.equal(c.stop,'LOAD');
        assert.equal(c.forwardExit,null);assert.equal(c.br(23),4);
        """)

    def test_numeric_rg_enable_resume_then_record_advance(self):
        self.run_js("""
        const c=configured([0xc4,0,0,0,255,0,0,0,0xcf,0,0,0,0x36,0,0,0,0x2e,0,0,0]);
        c.words.setUint16(0xf9,0x340);c.words.setUint16(0x340,0x380);
        c.memory.set([255,15,0xd2,0x4b,128,14,0xa0,15,0xe3],0x380);
        c.words.setUint16(0xac,0x410);c.words.setUint16(0x90,0x3a0);
        c.memory[0x92]=128;c.words.setUint16(0x124,0x500);
        // Skip RETEXT only on status 04. Record advance must use the same handler.
        c.memory.set([0x4e,4,1,0x2f, 12,1,0,0, 12,1,3,0xad, 0xcd,1,0,0],0x3a0);
        c.run(8);assert.equal(c.form.fields[0].type,11);
        assert.throws(()=>c.submit(['X']),/cifre/);
        assert.equal(c.br(18),0x500);assert.equal(c.forwardExit,null);
        c.submit(['2']);assert.equal(c.br(23),4);assert.equal(c.memory[0x410],0xf2);
        assert.equal(c.words.getUint16(0x89),0x385);
        const regs=[c.br(19),c.br(20),c.br(21)];
        c.run(3);assert.equal(c.pc,0x3a0);assert.equal(c.br(23),6);
        assert.equal(c.memory[0x80]&1,1);assert.equal(c.memory[0x88],0);
        assert.equal(c.words.getUint16(0x89),0x387);
        assert.equal(c.br(18),0x502);assert.equal(c.words.getUint16(0x500),0x30c);
        assert.deepEqual([c.br(19),c.br(20),c.br(21)],regs);
        assert.equal(c.forwardExit,null);
        c.run(6);assert.equal(c.stop,'LOAD');assert.equal(c.br(18),0x500);
        assert.equal(c.keyboardReturn,null);assert.equal(c.memory[0x80]&1,0);
        """)

    def test_enable_keyboard_status_and_optional_pop(self):
        self.run_js("""
        for(const keep of [0,1]){
          const c=configured([12,1,3,8+keep, 0x2e,0,0,0, 12,0,0,0]);
          c.words.setUint16(0x124,0x502);c.words.setUint16(0x500,0x304);
          c.keyboardReturn=0x500;c.memory[0x80]=0x85;
          assert.equal(c.inspect().name,keep?'ENABLE 0308':'ENABLE 0308,POP');
          c.step();assert.equal(c.memory[0x80],0x84);
          assert.equal(c.pc,0x308);assert.equal(c.br(18),keep?0x502:0x500);
          assert.equal(c.words.getUint16(0x500),0x304);
          if(keep){
            assert.equal(c.keyboardReturn,0x500);
            c.step();assert.equal(c.pc,0x304);assert.equal(c.br(18),0x500);
          }
          assert.equal(c.keyboardReturn,null);
        }
        """)

    def test_enable_validation_before_modifying_state(self):
        self.run_js("""
        for(const [b,d] of [[3,6],[1,0],[3,4]]){
          const c=configured([12,1,b,d]);
          c.memory[0x80]=1;c.words.setUint16(0x124,0x200);
          assert.throws(()=>c.step(),/non supportata|fuori programma|Stack BR18/);
          assert.equal(c.memory[0x80],1);assert.equal(c.br(18),0x200);
          assert.equal(c.pc,0x300);assert.equal(c.count,0);
        }
        """)

    def test_enter_record_advance(self):
        self.run_js("""
        const c=configured([0xc4,0,0,0, 255,0,0,0, 0xcf,0,0,0, 0x36,0,0,0, 0x2e,0,0,0]);
        c.words.setUint16(0xf9,0x340);c.words.setUint16(0x340,0x380);
        c.memory.set([255,15,0xd2, 1,128, 1,0,0x83, 11,128, 15,0xe3],0x380);
        c.words.setUint16(0xac,0x410);c.memory[0x411]=0xc2;
        c.words.setUint16(0x90,0x3a0);c.memory[0x92]=128;
        c.memory.set([12,1,0,0],0x3a0);
        c.words.setUint16(0x124,0x500);
        c.run(10);assert.match(c.stop,/ENTR/);
        const before=c.memory.slice();
        assert.throws(()=>c.submit(['A','']),/campo 2/);
        assert.throws(()=>c.submit(['A','X']),/campo 2/);
        assert.deepEqual(c.memory,before);
        c.submit(['a','1']);
        assert.deepEqual([...c.memory.slice(0x410,0x413)],[0xc1,0xc2,0xf1]);
        assert.equal(c.br(19),0x412);assert.equal(c.br(23),6);
        assert.equal(c.br(18),0x502);assert.equal(c.pc,0x3a0);
        assert.equal(c.words.getUint16(0x500),0x30c);
        assert.throws(()=>c.submit(['A','1']),/Nessun ENTR/);
        c.step();assert.equal(c.pc,0x30c);assert.equal(c.br(18),0x500);
        assert.equal(c.memory[0x80]&1,0);
        c.run(4);assert.equal(c.stop,'LOAD');
        """)

    def test_unshifted_navigation_commands(self):
        self.run_js("""
        for(const [key,scan] of [0x3a,0x31,0x32,0x33,0x34,0x35,0x36,0x37,0x38,0x39].entries()){
          const c=configured([0xc4,0,0,0, 255,0,0,0, 0xcf,0,0,0, 0x36,0,0,0, 0x2e,0,0,0]);
          c.words.setUint16(0xf9,0x340);c.words.setUint16(0x340,0x380);
          c.memory.set([255,15,0xd2, 11,128, 15,0xe3],0x380);
          c.words.setUint16(0xac,0x410);c.memory[0x410]=0xf1;
          c.words.setUint16(0x90,0x3a0);c.memory[0x92]=128;
          c.memory.set([11,0,2,1, 0xf7,5,0,0, 12,1,0,0],0x3a0);
          c.common.set([0xcd,1,0,0],0x200);
          c.words.setUint16(0x124,0x500);
          c.run(10);assert.match(c.stop,/ENTR/);
          for(const bad of [-1,10,1.5,'3',NaN])assert.throws(()=>c.submit([],bad),/CMD/);
          c.submit([],key);
          assert.equal(c.memory[0x410],0xf1);
          assert.equal(c.memory[0x8f]&31,2);assert.equal(c.br(23),2);
          assert.deepEqual([...c.memory.slice(0xa6,0xa8)],[scan,0xf0+key]);
          c.run(2);assert.equal(c.pc,0x3a4);
          assert.equal(c.memory[0x88],0xcf);assert.equal(c.keyboardReturn,0x500);
          c.run(4);assert.equal(c.stop,'LOAD');assert.equal(c.br(18),0x500);
          assert.equal(c.memory[0x88],0);assert.equal(c.keyboardReturn,null);
        }
        """)

    def test_ignored_command_resumes_entry(self):
        self.run_js("""
        const c=configured([0xc4,0,0,0,255,0,0,0,0xcf,0,0,0,0x36,0,0,0,0x2e,0,0,0]);
        const w=c.words,m=c.memory;
        w.setUint16(0xf9,0x340);w.setUint16(0x340,0x380);
        m.set([255,15,0xd2,11,128,15,0xe3],0x380);
        w.setUint16(0xac,0x410);w.setUint16(0x90,0x3a0);
        m[0x92]=128;m.set([12,1,0,0],0x3a0);w.setUint16(0x124,0x500);
        c.run(5);const before=c.form;
        c.submit([],3);c.run(5);
        assert.equal(c.form,before);assert.equal(c.pc,0x308);
        c.submit(['4']);c.run(5);
        assert.equal(m[0x410],0xf4);assert.equal(c.stop,'LOAD');
        """)

    def test_local_edit_and_binhex(self):
        self.run_js("""
        const c=configured([0x21,80,1,0,0x3c,82,1,255,0x49,84,5,0,
          0x49,85,5,4,0x2d,0,0,0,0x2e,0,0,0]);
        const m=c.memory,w=c.words;
        w.setUint16(0x24,0x350);w.setUint16(0x350,0x380);
        w.setUint16(0x150,0x410);w.setUint16(0x152,0x420);w.setUint16(0x154,0xab9f);
        m.set([255,255,64, 1,96,1,1,4,48, 35,96,1,1,4,50],0x380);
        m.set([193,194,195,196,197],0x410);m.fill(64,0x420,0x426);
        c.run(8);assert.equal(c.stop,'LOAD');
        assert.equal(decodeText(m.slice(0x430,0x434)),'ABDE');
        assert.equal(decodeText(m.slice(0x420,0x425)),'AB DE');
        assert.equal(decodeText(m.slice(0x500,0x506)),'AB9F9F');
        m[0x38a]=0xff;m[0x430]=0;
        assert.throws(()=>c.localFormat(0x410,1),/REBF/);
        assert.equal(m[0x430],0);
        """)

    def test_editor_entry_and_first_format(self):
        self.run_js("""
        const {ipl,parts}=system();
        parts[8]=255;
        const p=foregroundProfile(ipl,parts);
        p.disk={};
        const bytes=new Uint8Array(0x4600);
        bytes.set(Uint8Array.from('SYSEDIT1',x=>CP037.indexOf(x)));
        bytes.set([2,0x34,0,0,0,0x46,0x25,0],16);
        bytes.set([0x23,0x51,0,0,0xcf,128,3,0],0x234);
        const c=new CPU5288(bytes,true,p),w=c.words,m=c.memory;
        c.attached=true;w.setUint16(0xf9,0x350);w.setUint16(0x356,0x360);
        w.setUint16(0xac,0x410);m.set([255,15,0x9a,0x3a,2,64,0x84,15,0xb3],0x360);
        c.video.fill(193);c.step();c.step();
        assert.equal(c.form.fields[0].n,3);assert.equal(c.video[0],64);
        assert.throws(()=>c.codeAt(0x230,false),/fuori programma/);
        assert.throws(()=>new CPU5288(bytes,true,p,'4000'),/Formato/);
        bytes[7]=0;assert.throws(()=>new CPU5288(bytes,true,p),/Formato/);
        """)

    def test_binary_write_with_long_displacement(self):
        self.run_js("""
        const c=configured([0x3c,80,1,255]),w=c.words,m=c.memory;
        w.setUint16(0x24,0x350);w.setUint16(0x350,0x380);w.setUint16(0x150,0x410);
        m.set([255,255,64,3,0,3,1,4,0,0xa0,50,32,0,0,0,4,2],0x380);
        m.set([1,2,3],0x400);m.fill(64,0x410,0x450);
        c.step();
        assert.deepEqual([...m.slice(0x410,0x415)],[0,0,1,2,64]);
        assert.equal(m[0x445],3);assert.equal(m[0x446],64);
        m[0x38b]=31;assert.throws(()=>c.localFormat(0x410,1,m.slice(0x410)),/REBF/);
        """)

    def test_text_on_lab_disk_and_atomic_undo(self):
        raw = base64.b64encode(supplement({},documents=True)).decode()
        self.run_js("const source=new Blob([Buffer.from('"+raw+"','base64')]);"+r"""
        (async()=>{
          const d=await mount4000(source),initial=d.entries.size;
          const text='È una prova\n\n'+'altra riga\n'.repeat(16)+'Fine',width=80,limit=200;
          const bytes=documentBytes(text,width,limit),entry=d.entries.get('DIRLISTF');
          const row=s=>Uint8Array.from(s.padEnd(40),x=>CP037.indexOf(x));
          assert.throws(()=>documentBytes('abc',2,1),/colonne/);
          assert.throws(()=>documentBytes('a\nb',2,1),/limite/);
          assert.throws(()=>documentBytes('💾',80,1),/EBCDIC/);
          assert.throws(()=>d.planDocument('NUOVO',256,64000),/disponibili/);
          assert.throws(()=>d.planDocument('GESMOV',80,1),/presente/);
          assert.throws(()=>d.writeRecords(entry.name,row('A'),{title:'A',width,limit:1,bytes}),/limite/);
          assert.equal(d.image,source);assert.equal(d.changes,0);
          assert.equal(d.planDocument('LET',1,0).limit,64000);
          // Cross onto the second side of the index and share header sectors.
          for(let n=0;n<16;n++){
            const title='TEST '+n;
            const data=new Uint8Array((n+1)*40);
            data.set(d.records(entry.name));data.set(row(title),n*40);
            d.writeRecords(entry.name,data,{title,width,limit,bytes});
          }
          assert.equal(d.changes,16);assert.equal(entry.size,640);
          const copy=await mount4000(d.image);
          assert.equal(copy.entries.size,initial+16);
          for(let n=0;n<16;n++)assert.equal(readDocument(copy,'TEST '+n),text);
          assert.throws(()=>readDocument(copy,'GESMOV'),/assente/);
          assert.throws(()=>copy.planDocument('TEST 0',80,100),/presente/);
          assert.equal(copy.entries.get('DIRECTWK').size,0);
          assert.equal((await mount4000(source)).entries.size,initial);
          for(let n=0;n<16;n++)d.undo();
          assert.equal(d.entries.size,initial);assert.equal(entry.size,0);assert.equal(d.image,source);
        })().catch(err=>{console.error(err);process.exitCode=1;});
        """)

    def test_catalog_floppy_write_insert_delete_and_undo(self):
        raw = base64.b64encode(supplement({},documents=True)).decode()
        self.run_js("const source=new Blob([Buffer.from('"+raw+"','base64')]);"+"""
        (async()=>{
          const drive=await mount4000(source),e=drive.entries.get('DIRLISTF');
          assert.equal(e.size,0);assert.equal(drive.changes,0);
          const c=configured([0x31,2,255,8,0x30,2,255,8,0x35,66,255,8]);
          const i=0x400,m=c.memory,w=c.words;
          c.disk={floppy:drive};c.files.set(2,{dsn:2,floppy:true,name:e.name,i,entry:e,mode:0xc610});
          m[i+19]=128;w.setUint16(i+12,0x600);w.setUint16(i+28,40);
          w.setUint16(i+68,1);m[i+70]=16;w.setUint16(i+104,1);
          const row=s=>Uint8Array.from(s.padEnd(40),x=>CP037.indexOf(x));
          m.set(row('TEST'),0x600);c.step();
          m[0x611]=0xf1;c.step();assert.equal(drive.records(e.name)[17],0xf1);
          c.step();
          assert.equal(e.size,40);assert.ok(drive.deleted(e,1));
          drive.undo();assert.ok(!drive.deleted(e,1));
          const many=new Uint8Array(40*32);
          for(let n=0;n<32;n++)many.set(row('ROW'+n),n*40);
          drive.writeRecords(e.name,many);
          assert.equal((await mount4000(source)).entries.get(e.name).size,0);
          const again=await mount4000(drive.image);
          assert.deepEqual(await again.read(e.name),many);
          assert.equal(again.entries.get('DIRECTWK').size,0);
          assert.deepEqual(await again.read('GESMOV'),await drive.read('GESMOV'));
          assert.throws(()=>drive.writeRecords(e.name,new Uint8Array(4120)),/Spazio/);
          assert.throws(()=>drive.writeRecords(e.name,new Uint8Array(41)),/Formato/);
          drive.undo();drive.undo();assert.deepEqual(drive.records(e.name),row('TEST'));
          drive.undo();assert.equal(drive.image,source);
        })().catch(err=>{console.error(err);process.exitCode=1;});
        """)

    def test_gotab_reads_common_table(self):
        self.run_js("""
        const c=configured([11,0,2,1, 0x2e,0,0,0]);
        c.common.set([8,3,4,0],0x200);
        c.common.set([12,0,0,0],0x240);
        c.common.set([2,64],0x402);
        c.words.setUint16(0x102,1);c.words.setUint16(0x402,0xffff);
        c.run(2);assert.equal(c.location(),'CFA 0240');
        c.run(2);assert.equal(c.stop,'LOAD');
        """)

    def test_short_text_and_right_adjust(self):
        self.run_js("""
        const c=configured([0xc4,0,0,0, 255,0,0,0, 0xcf,0,0,0, 0x36,0,0,0]);
        c.words.setUint16(0xf9,0x340);c.words.setUint16(0x340,0x380);
        c.memory.set([255,15,0xd2, 1,149, 0x12,131, 0x32,130, 15,0xe3],0x380);
        c.words.setUint16(0xac,0x410);
        c.words.setUint16(0x90,0x3a0);c.memory[0x92]=128;
        c.memory.set([12,1,0,0],0x3a0);c.words.setUint16(0x124,0x500);
        c.run(5);
        assert.throws(()=>c.submit(['A'.repeat(23),'7','9']),/campo 1/);
        assert.throws(()=>c.submit(['test','AA','9']),/campo 2/);
        c.submit(['test','7','9']);
        assert.equal(decodeText(c.memory.slice(0x410,0x42d)),'TEST'.padEnd(22)+'   7009');
        """)

    def test_extended_prompts(self):
        self.run_js("""
        const c=configured([0xc4,0,0,0, 255,0,0,0, 0xcf,0,0,0]);
        c.words.setUint16(0xf9,0x340);c.words.setUint16(0x340,0x380);
        c.words.setUint16(0x8d,0x200);
        c.words.setUint16(0x2fe,0x400);c.words.setUint16(0x30e,0x401);
        c.memory.set([0xc1,0xc2],0x400);
        c.memory.set([255,15,0xd2,7,127,0,127,128,7,127,1,7,128,15,0xe3],0x380);
        c.run(5);assert.equal(c.form.count,2);
        assert.match(c.display(),/AB/);
        c.memory[0x385]=64;
        assert.throws(()=>c.previewFormat(0),/Indice esteso/);
        """)

    def test_extended_fixed_prompt_and_numeric_fill(self):
        self.run_js("""
        const c=configured([0xc4,0,0,0,255,0,0,0,0xcf,0,0,0]);
        const w=c.words,m=c.memory;
        w.setUint16(0xf9,0x340);w.setUint16(0x340,0x380);
        w.setUint16(0x8d,0x200);w.setUint16(0x300,0x400);
        m.set([0xc1,0xc2],0x400);m[0xca]=3;
        w.setUint16(0xac,0x410);w.setUint16(0x90,0x3a0);
        m[0x92]=128;w.setUint16(0x124,0x500);
        m.set([255,15,0xd2, 6,127,1,0,129, 0x3b,130,15,0xe3],0x380);
        c.previewFormat(0);c.stop='ENTR';
        assert.equal(decodeText(c.video.slice(160,162)),'AB');
        assert.deepEqual(c.form.fields,[{pos:80,n:3,type:11,offset:0,right:true}]);
        assert.throws(()=>c.submit(['A']),/cifre/);
        c.submit(['7']);assert.equal(decodeText(m.slice(0x410,0x413)),'007');
        """)

    def test_numeric_type_two_forward_exit(self):
        self.run_js("""
        const c=configured([0xc4,0,0,0,255,0,0,0,0xcf,0,0,0]);
        c.words.setUint16(0xf9,0x340);c.words.setUint16(0x340,0x380);
        c.memory.set([255,15,0xd2,0x42,128,15,0xe3],0x380);
        c.words.setUint16(0xac,0x410);c.words.setUint16(0x90,0x3a0);
        c.memory[0x92]=128;c.words.setUint16(0x124,0x500);
        c.run(8);assert.equal(c.form.fields[0].type,2);
        assert.throws(()=>c.submit(['A']),/cifre/);
        c.submit(['6']);assert.equal(c.br(23),4);
        assert.equal(c.memory[0x410],0xf6);assert.equal(c.forwardExit.at,0x385);
        """)

    def test_bypass_status_row_and_rewind(self):
        self.run_js("""
        const c=configured([]);
        c.words.setUint16(0xf9,0x340);c.words.setUint16(0x340,0x380);
        c.words.setUint16(0xac,0x410);c.screenPosition=0x1901;
        c.memory.set([255,15,0xd2,1,39,131,15,0x51,247,11,128,15,0xe3],0x380);
        assert.throws(()=>c.previewFormat(0),/oltre lo schermo/);
        c.showStatus=true;c.previewFormat(0);
        assert.deepEqual(c.form.fields,[{pos:1840,n:1,type:11,offset:40}]);
        c.memory[0x384]=128;
        assert.throws(()=>c.previewFormat(0),/oltre lo schermo/);
        c.memory[0x384]=39;c.screenPosition=0x1a01;
        assert.throws(()=>c.previewFormat(0),/oltre lo schermo/);
        """)

    def test_load_from_resource_table(self):
        self.run_js("""
        const c=configured([0xa5,81,3,32]);
        c.memory.set([0x2e,0,0,0],0x320);
        c.words.setUint16(0x150,0);c.words.setUint16(0x152,0x400);
        c.memory.set(Array.from('  D2    EXAMPLE ',ch=>CP037.indexOf(ch)),0x400);
        c.common.set([3,0],0xd6);
        c.common.set([240,2,0,0,0xc4,0xf1,0x40,0,0xc4,0xf2,0x44,0,255],0x300);
        c.step();
        assert.deepEqual(c.request,{name:'EXAMPLE',device:'D2',physical:'4400'});
        assert.equal(c.memory[0x322],0);
        assert.equal(c.stop,'LOAD EXAMPLE · D2');
        for(const unused of [0,0x400,0xffff]){
          c.words.setUint16(0x406,unused);
          assert.deepEqual(c.loadRequest(0x400),c.request);
        }
        assert.throws(()=>c.loadRequest(c.memory.length-15),/fuori partizione/);
        c.memory[0x400]=0xf1;
        assert.throws(()=>c.loadRequest(0x400),/altra partizione/);
        """)

    def test_partial_load_is_not_a_full_reload(self):
        self.run_js("""
        for(const option of [8,4,1]){
          const c=configured([0x2e,option,4,0]);
          c.memory.set(Array.from('  D2    EXAMPLE ',ch=>CP037.indexOf(ch)),0x400);
          assert.throws(()=>c.step(),option===8?/overlay/:/opzioni/);
          assert.equal(c.pc,0x300);assert.equal(c.request,null);
        }
        """)

    def test_srat_uses_iob_and_reports_missing_device(self):
        self.run_js("""
        const c=configured([0x2b,65,255,66,0x2b,65,255,66,0x2b,65,255,66]);
        c.common.set([3,0],0xd6);
        c.common.set([240,1,0,0,0xc4,0xf2,0x44,0,255],0x300);
        c.memory.set([0x40,192,4,64],0x44);
        c.memory.set([0xc4,0xf2],0x460);
        c.step();assert.equal(c.br(33),0x4400);assert.equal(c.memory[0x10e]&2,0);
        c.memory[0x461]=0xf1;
        c.step();assert.equal(c.br(33)>>8,0x40);assert.equal(c.memory[0x10e]&2,2);
        c.words.setUint16(0x46,0xff80);
        assert.throws(()=>c.step(),/IOB fuori/);
        """)

    def test_arithmetic_pair_and_indexed_return(self):
        self.run_js("""
        const c=configured([0x97,114,0,1,0x95,114,0,2,0x94,115,4,0,0x96,114,4,0,
          11,0,3,32, 0,0,3,20, 0x2e,0,0,0, 0,0,0,0, 12,156,0,0]);
        c.words.setUint16(0x124,0x500);c.words.setUint16(0x19c,4);
        c.words.setUint16(0x400,0x0102);c.words.setUint32(0x172,0);
        c.step();assert.equal(c.words.getUint32(0x172),0xffffffff);
        c.step();assert.equal(c.words.getUint32(0x172),1);
        c.step();assert.equal(c.words.getUint32(0x172),2);
        c.step();assert.equal(c.words.getUint32(0x172),0xffffff00);
        c.memory[0x80]=1;c.run(2);
        assert.equal(c.pc,0x318);assert.equal(c.br(18),0x500);
        assert.equal(c.memory[0x80],1);assert.equal(c.keyboardReturn,null);
        """)

    def test_common_format_read_only_preview(self):
        self.run_js("""
        const c=configured([]);
        c.disk={};c.attached=true;c.inCommon=true;c.pc=0x200;
        c.common.set([0xc7,5,0,0,0xcf,0,0,0],0x200);
        c.memory[0x88]=0xcf;c.showStatus=true;
        c.step();assert.equal(c.memory[0x88],0);assert.ok(c.showStatus);
        c.words.setUint16(0xf9,0x340);c.words.setUint16(0x340,0x380);
        c.words.setUint16(0xac,0x410);c.memory.set([0xc1,0xc2,0xf9],0x410);
        c.memory.set([255,15,0xd2,0x41,0,0x83,15,0x71,128,
                      1,0,0x62,8,128,1,128,0x32,128,15,0xe3],0x380);
        c.step();assert.ok(c.form.previewOnly);assert.equal(c.form.fields.length,0);
        // Control 71 moves both the screen and record positions back one.
        assert.equal(c.display().split('\\n')[1].trim(),'AB9');assert.match(c.stop,/ENTR/);
        const before=c.memory.slice();
        assert.throws(()=>c.submit([]),/sola lettura/);
        assert.deepEqual(c.memory,before);
        """)

    def test_double_buffer_read_without_writes(self):
        self.run_js("""
        (async()=>{
          const c=configured([0x22,65,255,0,0x20,65,255,9,0x20,65,255,9,
            0x20,65,255,7,0x20,193,255,80,0x30,65,255,8]);
          const w=c.words,m=c.memory,i=0x400;
          m.fill(0,i,i+128);m.set([68,192,4,0],0x44);
          const entry={name:'TEST',position:8,length:256,size:768,first:129,last:131,
                       label:new Uint8Array(128).fill(64)};
          const reads=[];
          c.disk={entries:new Map([['TEST',entry]]),read:async(name,a,n)=>{
            reads.push(a);return new Uint8Array(n).fill(1+a/256);
          }};
          m.set(Array.from('TEST ',x=>CP037.indexOf(x)),0x380);
          w.setUint16(i+0x14,0x380);w.setUint16(i+0x18,0x602);
          w.setUint16(i+0x4c,0xc010);w.setUint16(i+12,0x800);
          m[i+0x13]=32;w.setUint16(i+0x20,0x682);
          assert.throws(()=>c.step(),/doppio buffer/);assert.equal(c.files.size,0);
          w.setUint16(i+0x20,0x702);w.setUint16(0x150,3);
          c.run(2);await c.finishRead();assert.equal(m[0x800],1);
          c.step();await c.finishRead();assert.equal(m[0x800],2);
          assert.equal(m[0x600],1);assert.equal(m[0x700],2);
          c.step();assert.equal(c.pending,null);assert.equal(m[0x800],1);
          c.step();await c.finishRead();assert.equal(m[0x800],3);
          assert.deepEqual(reads,[0,256,512]);assert.equal(m[0x600],3);
          c.step();assert.match(c.stop,/scrittura su disco bloccata/);
          assert.equal(c.ramWrites,0);
        })().catch(err=>{console.error(err);process.exitCode=1;});
        """)

    def test_decimal_and_open(self):
        self.run_js("""
        const c=configured([0x11,2,0x20,0x70, 0x10,0x12,2,0x90,
                            0xa7,0x12,1,80, 0xaa,80,3,32, 0x22,10,0,0]);
        c.words.setUint16(0x320,3);
        c.run(10);
        assert.equal(c.decimal(2),-5n);
        assert.equal(c.decimal(0x12),4n);
        assert.equal(c.br(40),12);
        assert.match(c.stop,/OPEN · archivio 10/);
        assert.equal(c.pc,0x310);
        """)

    def test_short_branch_and_binary_operations(self):
        self.run_js("""
        const c=start('UNO');
        c.memory.set([0x99,90,255,255, 0x91,90,0,2, 0x93,90,0,1,
                      0x68,90,0,254, 0x99,92,0,2, 0x6d,92,90,1,
                      255,0,0,0, 0x40,109,255,255, 4,109,3,40,
                      255,0,0,0, 0x2e,0,0,0],768);
        c.run(10);assert.equal(c.count,9);
        assert.equal(c.br(45),0);assert.equal(c.stop,'LOAD');
        assert.equal(c.memory[269]&4,0);
        """)

    def test_decimal_and_byte_operations(self):
        self.run_js("""
        const c=start('UNO');
        c.memory.set([0x99,80,4,0, 0x99,82,0xab,0xcd, 0x4a,83,4,0,
                      0xa6,0x22,1,82, 0x74,0x22,81,4, 0x84,0x32,4,4,
                      0xb9,1,80,16, 0xb1,4,80,16, 0xb3,1,80,16,
                      0xbd,2,80,16, 0xb7,4,80,19, 255,0,0,0, 0x2e,0,0,0],768);
        c.memory.set([0xc6,0xf0],1024);
        c.run(20);assert.equal(c.stop,'LOAD');
        assert.equal(c.br(41),0xabf0);
        assert.equal(decodeText(c.memory.slice(0x230,0x240)),'           44016');
        assert.deepEqual([...c.memory.slice(1040,1044)],[4,4,4,4]);
        """)

    def test_imd(self):
        raw = build_image(2, 'DEMO88', {n: program(n) for n in ('CIAO','SHOW')})
        self.run_js("const raw=Uint8Array.from(Buffer.from('" +
                    base64.b64encode(raw).decode() + "','base64'));"+"""
        const m=readIMD(raw);
        for(const n of ['CIAO','SHOW']) assert.deepEqual(m.get(n),obj(n));
        assert.throws(()=>readIMD(raw.slice(0,-1)));
        assert.throws(()=>readIMD(new Uint8Array(100)));
        """)

    def test_double_sided_diskette(self):
        self.run_js("""
        (async()=>{
          const parts=['IMD',new Uint8Array([26])];
          for(let t=0;t<77;t++)for(let h=0;h<2;h++){
            const count=t?8:26;
            parts.push(new Uint8Array([t||h?3:0,t,h,count,t?3:h]));
            parts.push(new Uint8Array(Array.from({length:count},(_,i)=>count-i)));
            for(let id=count;id;id--){
              const s=new Uint8Array(t?1024:h?256:128).fill(64);
              const put=(pos,str)=>s.set(Array.from(str,ch=>CP037.indexOf(ch)),pos);
              if(!t && !h && id===7){
                put(0,'VOL1');put(71,'M');put(75,'3');
              }else if(!t && h && id===3){
                put(128,'HDR1 TEST');put(150,' 1024R01008301101');
                put(181,' 128  768');put(201,'D01102');
              }else if(t===1 && !h && id===8)s[1023]=0xc1;
              else {parts.push(new Uint8Array([2,0xc2]));continue;}
              parts.push(new Uint8Array([1]),s);
            }
          }
          const file=new Blob(parts),disk=await mount4000(file);
          assert.equal(disk.entries.get('TEST').size,1280);
          assert.deepEqual([...await disk.read('TEST',1023,3)],[193,194,194]);
          await assert.rejects(disk.read('TEST',1280,1),/fuori/);
          await assert.rejects(mount4000(file.slice(0,-1)),/incompleto/);
          const c=configured([0x2e,0,0,0]);c.disk={floppy:disk};
          assert.equal(c.driveFor({floppy:true}),disk);
          assert.equal(c.driveFor({floppy:false}),c.disk);
        })().catch(err=>{console.error(err);process.exitCode=1;});
        """)

    def test_fixed_prompt(self):
        self.run_js("""
        const c=configured([0xc4,0,0,0, 255,0,0,0, 0xcf,0,0,0]);
        c.words.setUint16(0xf9,0x340);c.words.setUint16(0x340,0x380);
        c.words.setUint16(0x8d,0x360);c.words.setUint16(0x362,0x410);
        c.memory.set([0xc1,0xc2],0x410);c.memory[0xca]=3;
        c.memory.set([255,15,0xd2, 6,128,6,1,129, 2,128,15,0xe3],0x380);
        c.run(5);
        assert.equal(c.cells()[160].char,'A');assert.equal(c.cells()[161].char,'B');
        assert.deepEqual(c.form.fields,[{pos:80,n:1,type:2,offset:0}]);
        """)

    def test_print_to_memory_only(self):
        self.run_js("""
        const c=configured([0x22,65,255,0,0x30,1,255,8,0x30,2,255,8]);
        const i=0x400,m=c.memory,w=c.words;
        c.disk={};m.fill(0,i,i+128);m.set([128,64,4,0],0x44);
        w.setUint16(i+0x4c,0x4094);m[i+0x13]=64;
        w.setUint16(i+12,0x600);w.setUint16(i+0x1c,8);
        m.set([0x15,0xc1,0x0d,0x34,0x4c,2,0xc2,12],0x600);
        c.run(3);assert.equal(c.pc,0x308);assert.match(c.stop,/bloccata/);
        const q=c.printers.get('8000');assert.equal(q.records,1);
        assert.equal(q.pages[0].join('\\n'),'\\nA\\n\\nB');
        q.write([0x2b,0xc2,2,66,0xc3,13,0xc4]);assert.equal(q.pages[1][0],'D');
        assert.throws(()=>q.write([0x34]),/incompleto/);
        assert.throws(()=>q.write([0x2f]),/non gestito/);
        """)

    def test_volatile_print_updates(self):
        self.run_js("""
        (async()=>{
          const c=configured([0x30,0x81,255,80]);
          const bytes=Uint8Array.of(1,2,3,4,5,6);
          c.disk={read:async(name,offset,n)=>bytes.subarray(offset,offset+n)};
          c.printUpdates=true;
          const i=0x400,w=c.words;
          const f={i,dsn:1,mode:0xf094,name:'TEST',entry:{length:2,size:6}};
          c.files.set(1,f);
          w.setUint16(i+0x4c,f.mode);w.setUint16(i+0x1c,2);c.memory[i+0x13]=128;
          w.setUint16(0x150,2);c.memory.set([3,4],0x600);
          c.deliverRecord(f,0x600,2);
          assert.equal(c.printUpdate(0x81,255,80),null);
          c.files.set(2,{printer:true});
          w.setUint16(0x150,1);
          assert.equal(c.printUpdate(0x81,255,80),null);
          w.setUint16(0x150,2);f.buffer={pb:0x602,start:0,end:6};
          c.memory.set([8,9],0x600);c.step();
          assert.equal(c.ramWrites,1);assert.equal(c.stop,'');assert.equal(f.buffer,null);
          c.memory.fill(0,0x600,0x602);
          assert.deepEqual([...await c.readRange(f,1,4)],[2,8,9,5]);
          assert.deepEqual([...await c.readRange(f,3,1)],[9]);
          assert.deepEqual([...bytes],[1,2,3,4,5,6]);
          const fresh=configured([0x2e,0,0,0]);fresh.disk=c.disk;
          assert.deepEqual([...await fresh.readRange(f,2,2)],[3,4]);
        })().catch(err=>{console.error(err);process.exitCode=1;});
        """)

    def test_guard_keyed_print_updates(self):
        self.run_js("""
        const c=configured([0x30,1,255,8,0x30,1,255,8]),w=c.words,i=0x400;
        const f={dsn:1,i,name:'TEST',entry:{size:4,length:2},mode:0xf690,
          current:{record:1,src:0x500,offset:0,key:Uint8Array.of(0xc1)}};
        c.disk={};c.files.set(1,f);c.files.set(2,{printer:true});
        w.setUint16(i+0x4c,f.mode);w.setUint16(i+0x1c,2);c.memory[i+0x13]=128;
        w.setUint16(i+0x44,1);c.memory[i+0x46]=0;
        w.setUint16(i+0x68,1);w.setUint16(i+12,0x600);c.memory.set([0xc1,0xf2],0x600);
        assert.equal(c.printUpdate(1,255,8),null);
        c.printUpdates=true;c.step();assert.equal(c.ramWrites,1);
        c.memory[0x600]=0xc2;c.step();
        assert.match(c.stop,/bloccata/);assert.equal(c.ramWrites,1);
        assert.deepEqual([...c.overlay.get('TEST').get(1)],[0xc1,0xf2]);
        """)

    def test_divide_and_shift(self):
        self.run_js("""
        const c=configured([0x17,0x82,0x52,0x22,0x1e,0x82,0x82,16,0x16,0x22,0x82,16]);
        c.storeDecimal(0x52,-125n);c.storeDecimal(0x22,2n);
        c.step();assert.equal(c.decimal(0x82),-62n);assert.equal(c.decimal(0x52),-1n);
        c.step();assert.equal(c.decimal(0x82),-6n);
        c.step();assert.equal(c.memory[0x220],64);assert.equal(c.decimal(0x22),0n);
        """)

    def test_flat_disk_reads_on_demand(self):
        self.run_js("""
        (async()=>{
          const raw=new Uint8Array(10027008),ranges=[];
          const put=(pos,s)=>raw.set(Array.from(s,x=>CP037.indexOf(x)),pos);
          raw.fill(64,768,32768);put(768,'VOL1');
          for(let pos=896;pos<32768;pos+=128)put(pos,'D');
          put(896,'HDR1 SAMPLE');put(918,'  256R00129100130');
          put(949,'  80   32');put(969,'D00131');
          raw[32768]=0xc1;raw[32768+479]=0xc2;
          const file={size:raw.length,slice:(a,b)=>{
            ranges.push([a,b]);return {arrayBuffer:async()=>raw.slice(a,b).buffer};
          }};
          const disk=await mount4400(file);
          assert.deepEqual(ranges,[[0,32768]]);
          assert.equal(disk.entries.get('SAMPLE').size,480);
          const data=await disk.read('SAMPLE',400,80);
          assert.equal(data.at(-1),0xc2);
          data.fill(0);assert.equal(raw[32768+479],0xc2);
          assert.deepEqual(ranges.at(-1),[33168,33248]);
          await assert.rejects(disk.read('SAMPLE',400,81),/fuori/);
          await assert.rejects(disk.read('MISSING'),/assente/);
          assert.equal(disk.reads,1);
          raw[778]=0xc1;await assert.rejects(mount4400(file),/protetto/);
          raw[778]=64;put(970,'00132');
          await assert.rejects(mount4400(file),/Estensione/);
        })().catch(err=>{console.error(err);process.exitCode=1;});
        """)

    def test_claim_index_insert_append_and_protection(self):
        self.run_js("""
        const c=configured([0x31,2,255,8,0x30,2,255,8,0x31,2,255,8]),i=0x400;
        const e={name:'INDSINSI',data:new Uint8Array(42),size:0,length:14,loaded:true};
        const f={name:e.name,i,entry:e,dsn:2,mode:0xc610};
        c.files.set(2,f);c.claimIndexes.set(e.name,e);c.disk={};
        const row=n=>Uint8Array.from(String(n).padStart(14,'0'),x=>CP037.indexOf(x));
        c.memory[i+19]=128;c.words.setUint16(i+12,0x500);
        c.words.setUint16(i+68,1);c.memory[i+70]=13;
        c.memory.set(row(2),0x500);c.step();
        c.words.setUint16(i+104,2);c.memory.set(row(3),0x500);c.step();
        c.memory.set(row(1),0x500);c.step();
        assert.deepEqual([...e.data],[...row(1),...row(2),...row(3)]);
        assert.equal(e.size,42);assert.equal(c.ramWrites,3);
        assert.throws(()=>c.writeClaimIndex(f,true),/pieno/);
        c.claimIndexes.clear();assert.equal(c.claimIndexTarget(2,255,8),null);
        """)

    def test_daily_pointer_and_optional_filters(self):
        self.run_js("""
        const {ipl,parts}=system();parts[8]=255;
        const p=foregroundProfile(ipl,parts),bytes=obj('UNO');
        const text=s=>Uint8Array.from(s,x=>CP037.indexOf(x));
        p.refresh=0xf400;
        const e={length:640,position:8,first:129,last:133,size:1280};
        p.disk={entries:new Map([['SINGIOR',e]])};
        bytes.set(text('SINAG2  '));bytes.set([1,21],22);
        const c=new CPU5288(bytes,true,p,'4000'),i=0x400,m=c.memory,w=c.words;
        m.fill(0,i,i+128);
        m.set([0x44,192,4,0],0x44);w.setUint16(i+20,0x500);
        m.set(text('SINGIOR'.padEnd(17)),0x500);
        w.setUint16(i+24,0x604);w.setUint16(i+76,0xc014);
        m[0xf100]=1;assert.throws(()=>c.openPointer(65,255,0),/temporanea/);
        m[0xf100]=0;c.openPointer(65,255,0);
        assert.equal(w.getUint16(i+24),0xf105);
        c.startRead(1,255,9);assert.equal(c.pending.n,640);assert.equal(c.pending.addr,0xf100);
        const d=new CPU5288(bytes,true,p,'4000');
        d.form={index:6,fields:[{n:1,type:1,pos:0,offset:0},{n:6,type:11,pos:1,offset:1}],record:0x510};
        d.stop='ENTR';d.keyboardEvent=()=>0x300;
        d.submit(['5','']);assert.equal(decodeText(d.memory.slice(0x510,0x517)),'5      ');
        """)

    def test_claim_trial_export_undo_and_reject_partial(self):
        self.run_js("""
        (async()=>{
          const raw=new Uint8Array(10027008),text=s=>Uint8Array.from(s,x=>CP037.indexOf(x));
          raw.fill(64,768,32768);raw.set(text('VOL1'),768);
          for(let pos=896;pos<32768;pos+=128)raw.set(text('D'),pos);
          const names=['INDSINSI','INDSINPO','INDSINIT','INDSINDA','INDSINTA'];
          for(const [j,n] of ['STORSIN',...names].entries()){
            const pos=896+j*128,start=129+j*3;
            raw.set(text('HDR1 '+n),pos);
            raw.set(text('  256R00'+start+'100'+(start+2)),pos+22);
            raw.set(text(j?'  14  242':' 256    0'),pos+53);
            raw.set(text('D00'+(start+(j?1:3))),pos+73);
          }
          const original=new Blob([raw]),disk=await mount4400(original);
          const task={claims:9,disk,ramWrites:1,stop:'LOAD',request:{name:'INIZIO'},
            overlay:new Map([['STORSIN',new Map([[2,new Uint8Array(256).fill(193)]])]]),
            claimIndexes:new Map()};
          assert.throws(()=>claimResult(task),/incompleta/);
          for(const name of names)task.claimIndexes.set(name,{
            loaded:true,data:text('A'.repeat(10)+'0002'+'B'.repeat(10)+'0003'),size:28});
          const result=claimResult(task);
          assert.equal(disk.image,original);
          disk.applyClaims(result);assert.equal(disk.changes,1);
          const copy=await mount4400(disk.image);
          assert.equal((await copy.read('STORSIN'))[256],193);
          for(const name of names)assert.deepEqual(await copy.read(name),task.claimIndexes.get(name).data);
          assert.throws(()=>disk.applyClaims(result),/cambiata/);
          assert.throws(()=>disk.undoMovement(),/Nessuna/);
          disk.undoClaims();assert.equal(disk.image,original);
          assert.equal(disk.entries.get(names[0]).size,14);
          task.claimIndexes.get(names[1]).data[27]=0xf9;
          assert.throws(()=>claimResult(task),/riferimento/);
          assert.equal(disk.changes,0);
        })().catch(err=>{console.error(err);process.exitCode=1;});
        """)

    def test_movement_copy_and_reopen(self):
        self.run_js("""
        (async()=>{
          const raw=new Uint8Array(10027008);
          const put=(pos,s)=>raw.set(Array.from(s,x=>CP037.indexOf(x)),pos);
          raw.fill(64,768,32768);put(768,'VOL1');
          for(let pos=896;pos<32768;pos+=128)put(pos,'D');
          put(896,'HDR1 MOVICODI');put(918,'  256R00129100159');
          put(949,'  78  214');put(969,'D00160');
          const last=32768+98*78;
          put(last,'99'+'EXAMPLE'.padEnd(20));
          put(32768,'01'+'0'.repeat(20));
          const original=new Blob([raw]),disk=await mount4400(original);
          await assert.rejects(disk.editMovement(1,'DEMO'),/disattivata/);
          await assert.rejects(disk.editMovement(2,'DEMO'),/posizione/);
          await assert.rejects(disk.editMovement(100,'DEMO'),/codice/);
          await assert.rejects(disk.editMovement(99,'Z'.repeat(21)),/20 caratteri/);
          assert.equal(disk.changes,0);
          await disk.editMovement(99,'DEMO');
          const copy=await mount4400(disk.image);
          assert.equal(await copy.describeMovement(99),'DEMO');
          const result=new Uint8Array(await disk.image.arrayBuffer());
          assert.equal(result.length,raw.length);
          assert.ok(result.every((v,i)=>v===raw[i] || (i>=last+2 && i<last+22)));
          await disk.editMovement(99,'OTHER');
          assert.equal(disk.undoMovement(),99);
          assert.equal(await disk.describeMovement(99),'DEMO');
          disk.undoMovement();
          assert.equal(disk.image,original);
          assert.equal(await disk.describeMovement(99),'EXAMPLE');
          assert.throws(()=>disk.undoMovement(),/Nessuna/);
        })().catch(err=>{console.error(err);process.exitCode=1;});
        """)

    def test_wide_rows_filtered_only_for_display(self):
        obj = base64.b64encode(viewer('TEST','CONTGIOR',145,'',movement=True)).decode()
        self.run_js("const service=Buffer.from('"+obj+"','base64');"+"""
        (async()=>{
          const {ipl,parts}=system();parts[8]=31;
          const c=new CPU5288(service,true,foregroundProfile(ipl,parts),'4000');
          const data=new Uint8Array(7*145).fill(0xc1);
          data[1]=0x3a;data[72]=0xc2;data[73]=0xc3;data[144]=0xc4;
          const entry={length:145,position:9,size:data.length,first:129,last:132,
                       label:new Uint8Array(128).fill(64)};
          c.disk={entries:new Map([['CONTGIOR',entry]]),read:async(_,s,n)=>data.slice(s,s+n)};
          for(let i=0;i<10000&&!c.stop;i++){
            c.step();if(c.pending)await c.finishRead();
          }
          assert.match(c.stop,/ENTR/);
          assert.equal(c.video[6*80+8],64);assert.equal(data[1],0x3a);
          assert.equal(c.video[6*80+79],0xc2);assert.equal(c.video[7*80+7],0xc3);
          assert.equal(c.video[7*80+78],0xc4);
          assert.equal(decodeText(c.memory.slice(0x560,0x564)),'0007');
          assert.equal(c.ramWrites,0);
        })().catch(err=>{console.error(err);process.exitCode=1;});
        """)

    def test_system_date_and_arithmetic(self):
        self.run_js("""
        const c=configured([0x12,0xd1,0xa1,0xc1, 0xab,81,3,32,
                            0x18,0xe1,0xd1,0x30, 0x1b,0xe1,0xd0,15]);
        setSystemDate(c,'2000-02-29');
        assert.deepEqual([...c.common.slice(192,197)],[100,0,60,2,29]);
        assert.throws(()=>setSystemDate(c,'2001-02-29'),/data/);
        c.storeDecimal(0xa1,131073n,32);c.storeDecimal(0xc1,65536n);
        c.words.setUint16(0x150,17);c.words.setUint16(0x320,5);
        c.run(4);
        assert.equal(c.decimal(0xd1),2n);assert.equal(c.decimal(0xb1),1n);
        assert.equal(c.decimal(0xe1),-6n);
        assert.equal(c.br(40),3);assert.equal(c.br(41),2);
        """)

    def test_pointer_and_logical_buffer_reads_without_writes(self):
        self.run_js("""
        (async()=>{
          for(const mode of [0xc014,0xf090]){
            const c=configured([0x22,65,255,0,0x20,129,255,80,0x30,129,255,80]);
            const w=c.words,m=c.memory,i=0x400;
            m.fill(0,i,i+128);m.set([68,128,4,64],0x44);
            const entry={name:'TEST',position:8,length:8,size:8,first:129,last:129,
                         label:new Uint8Array(128).fill(64)};
            c.disk={entries:new Map([['TEST',entry]]),read:async()=>new Uint8Array(8).fill(0xc1)};
            m.set(Array.from('TEST ',x=>CP037.indexOf(x)),0x380);
            w.setUint16(i+0x14,0x380);w.setUint16(i+0x18,0x602);
            w.setUint16(i+0x4c,mode);w.setUint16(i+12,0x800);
            w.setUint16(0x150,1);c.run(2);await c.finishRead();
            const addr=mode===0xc014?0x600:0x800;
            assert.equal(w.getUint16(i+12),addr);
            assert.equal(decodeText(m.slice(addr,addr+8)),'AAAAAAAA');
            c.step();assert.match(c.stop,/scrittura su disco bloccata/);
            assert.equal(c.ramWrites,0);
          }
        })().catch(err=>{console.error(err);process.exitCode=1;});
        """)

    def test_pointer_io_and_record_zero(self):
        self.run_js("""
        (async()=>{
          const c=configured([0x22,65,255,0, 0x20,129,255,80, 0x36,1,0,0,
                              0x20,1,255,9, 0x20,129,255,80, 0x2e,0,0,0]);
          const w=c.words,m=c.memory,i=0x400;
          m.fill(0,i,i+128);
          const entry={name:'TEST',position:8,length:128,size:512,first:129,last:130};
          let reads=0;
          c.disk={entries:new Map([['TEST',entry]]),read:async(name,start,n)=>{
            reads++;assert.equal(name,'TEST');assert.equal(start,0);assert.equal(n,256);
            return Uint8Array.from({length:n},(_,j)=>j);
          }};
          m.set([68,128,4,64],0x44);
          m.set(Array.from('TEST ',x=>CP037.indexOf(x)),0x380);
          w.setUint16(i+0x14,0x380);w.setUint16(i+0x18,0x602);
          w.setUint16(i+0x4c,0xa014);w.setUint16(i+0x1c,128);
          w.setUint16(0x150,1);w.setUint16(0x124,0x500);
          w.setUint16(i+0x10,0x340);m[i+0x12]=128;m[0x340]=12;
          c.run(2);assert.equal(c.files.size,1);assert.equal(reads,0);
          assert.equal(w.getUint16(i+0x30),8);assert.ok(m[i+0x13]&128);
          await c.finishRead();c.run(2);
          assert.equal(reads,1);assert.equal(w.getUint16(i+12),0x680);
          assert.equal(m[0x680],128);assert.equal(w.getUint16(i+0x68),2);
          w.setUint16(0x150,0);c.step();
          assert.equal(c.pc,0x340);assert.equal(c.br(22),i);assert.equal(c.br(23),4);
          assert.equal(w.getUint16(i+4),0x3412);assert.equal(reads,1);
          c.step();assert.equal(c.pc,0x314);
        })().catch(err=>{console.error(err);process.exitCode=1;});
        """)

    def test_keyed_file(self):
        self.run_js("""
        (async()=>{
          for(const mode of [0xb650,0xc610]){
          const c=configured([0x22,65,255,0,0x20,129,255,0xe1,0x20,129,255,0xe1]);
          const w=c.words,m=c.memory,i=0x400;
          m.fill(0,i,i+128);
          const entry={name:'TEST',position:8,length:2,size:8,first:129,last:129,
                       label:new Uint8Array(128).fill(64)};
          const data=Uint8Array.from('01030507',x=>CP037.indexOf(x));
          c.disk={entries:new Map([['TEST',entry]]),read:async(name,a,n)=>data.slice(a,a+n)};
          m.set([68,128,4,64],0x44);
          m.set(Array.from('TEST ',x=>CP037.indexOf(x)),0x380);
          w.setUint16(0x18,0x350);m.set([7,0,0,0,1,3,0,3],0x350);
          w.setUint16(i+0x14,0x380);w.setUint16(i+0x18,0x602);
          w.setUint16(i+0x4c,mode);w.setUint16(i+0x44,1);m[i+0x46]=1;
          w.setUint16(i+12,0x800);m[i+0x13]=1;
          w.setUint16(0x124,0x500);w.setUint16(i+0x10,0x340);m[i+0x12]=128;
          c.step();await c.finishRead();
          assert.equal(w.getUint16(0x352),3);assert.equal(m[0x70e],4);
          w.setUint16(0x1ee,0xf0f3);c.step();await c.finishRead();
          assert.equal(w.getUint16(0x800),0xf0f3);assert.equal(w.getUint16(i+0x68),2);
          w.setUint16(0x1ee,0xf0f4);c.step();await c.finishRead();
          assert.equal(w.getUint16(i+4),0x3702);
          assert.equal(w.getUint16(0x800),0xf0f5);assert.equal(c.pc,0x340);
          }
        })().catch(err=>{console.error(err);process.exitCode=1;});
        """)

    def test_keyed_read_deleted_tail_preserves_buffer(self):
        self.run_js("""
        (async()=>{
          for(const direct of [true,false]){
            const c=configured([0x2e,0,0,0]),i=0x400,w=c.words;
            const entry={length:2,size:4,label:new Uint8Array(128)};
            entry.label[122]=255;
            const file={name:'TEST',entry,mode:0xb650,i};
            const bytes=Uint8Array.of(1,2,255,255);
            c.readRange=async(f,start,n)=>bytes.slice(start,start+n);
            let status;c.fileStatus=(f,code,resume)=>{status=code;return resume;};
            w.setUint16(i+12,0x800);w.setUint16(0x800,0xc1c2);
            c.pending={file,key:0,argument:Uint8Array.of(3),direct};
            await c.searchKey(c.pending);
            assert.equal(status,0x3702);
            assert.equal(w.getUint16(i+0x68),direct?3:2);
            assert.equal(w.getUint16(0x800),direct?0xc1c2:0xffff);
            assert.equal(c.pending,null);
          }
        })().catch(err=>{console.error(err);process.exitCode=1;});
        """)

    def test_listing_skips_deleted_rows(self):
        self.run_js("""
        (async()=>{
          const c=configured([0x2e,0,0,0]),i=0x400,w=c.words;
          const entry={length:11,size:33,label:new Uint8Array(128)};
          entry.label[122]=0x6c;
          const file={name:'INDANAG',entry,mode:0xf090,i,dsn:1};
          const bytes=new Uint8Array(33);
          bytes[10]=bytes[32]=0x6c;bytes[11]=0xf1;
          c.legacyList=true;c.files.set(1,file);
          let reads=0;c.readRange=async()=>{reads++;return bytes;};
          let status;c.fileStatus=(f,code,resume)=>{status=code;return resume;};
          w.setUint16(i+12,0x800);w.setUint16(i+0x68,0);
          c.startRead(1,255,9);await c.finishRead();
          assert.equal(w.getUint16(i+0x68),2);
          assert.equal(c.memory[0x800],0xf1);
          c.startRead(1,255,9);await c.finishRead();
          assert.equal(status,0x3701);assert.equal(reads,1);
          assert.equal(c.memory[0x800],0xf1);
        })().catch(err=>{console.error(err);process.exitCode=1;});
        """)

    def test_listing_layout_on_cache_hit(self):
        self.run_js("""
        const c=configured([0x2e,0,0,0]),i=0x400,m=c.memory;
        const f={i,name:'PORTAFRC',entry:{length:512},mode:0xb054,
          buffer:{pb:0x1004,start:0,end:512}};
        c.legacyList=true;m[i+0x4d]=4;
        m.set([1,2,3],0x1000+53);m.set([4,5,6,7,8],0x1000+94);
        m.set([9,10,11],0x1000+100);
        for(let j=0;j<2;j++){
          c.deliverRecord(f,0x1000,1);
          assert.deepEqual([...m.slice(0x1000+97,0x1000+105)],[1,2,3,4,5,6,7,8]);
          assert.deepEqual([...m.slice(0x1000+127,0x1000+130)],[9,10,11]);
        }
        """)

    def test_indexed_producer_update_requires_matching_module_and_key(self):
        self.run_js("""
        const c=configured([0x30,1,255,8]),w=c.words,i=0x400;
        const f={dsn:1,i,name:'ANAPROD',entry:{size:4,length:2},mode:0xc610,
          current:{record:1,src:0x500,offset:0,key:Uint8Array.of(0xc1)}};
        c.disk={};c.files.set(1,f);c.files.set(2,{printer:true});
        w.setUint16(i+0x4c,f.mode);w.setUint16(i+0x1c,2);c.memory[i+0x13]=128;
        w.setUint16(i+0x44,1);c.memory[i+0x46]=0;
        w.setUint16(i+0x68,1);w.setUint16(i+12,0x600);c.memory.set([0xc1,0xf2],0x600);
        c.printUpdates=true;assert.equal(c.printUpdate(1,255,8),null);
        c.moduleName='RITPRO';assert.ok(c.printUpdate(1,255,8));
        c.memory[0x600]=0xc2;assert.equal(c.printUpdate(1,255,8),null);
        c.memory[0x600]=0xc1;c.step();assert.equal(c.ramWrites,1);
        assert.deepEqual([...c.overlay.get('ANAPROD').get(1)],[0xc1,0xf2]);
        """)

    def test_checkpoint_retains_only_disk_handle(self):
        self.run_js("""
        const c=configured([0x2e,0,0,0]);
        c.disk={read:async()=>{}};
        assert.throws(()=>c.copyAtForm(),/modulo fermo/);
        c.form={fields:[{n:2}]};c.stop='ENTR';
        c.files.set(1,{buffer:{start:0}});
        c.words.setUint16(0x400,0x1234);
        const saved=c.copyAtForm();
        c.files.get(1).buffer.start=32;c.form.fields[0].n=3;
        c.memory[0x400]=0;c.video[0]=0xc1;
        assert.equal(saved.disk,c.disk);assert.equal(saved.display()[0],' ');
        assert.equal(saved.files.get(1).buffer.start,0);
        assert.equal(saved.form.fields[0].n,2);
        assert.equal(saved.words.getUint16(0x400),0x1234);
        saved.memory[0x400]=0xab;assert.equal(saved.words.getUint16(0x400),0xab34);
        """)

    def test_block_insert(self):
        self.run_js("""
        const c=configured([0x31,6,255,8]);
        c.disk={};const before=c.memory.slice();
        c.step();assert.equal(c.pc,0x300);
        assert.match(c.stop,/WRTI.*bloccata/);
        assert.deepEqual(c.memory,before);
        """)

    def test_acknowledge_and_refuse_write(self):
        self.run_js("""
        const c=configured([0xc7,9,126,128, 0x30,129,255,80]);
        c.disk={};
        c.words.setUint16(0x17e,0x500);c.words.setUint16(0x180,0);
        c.run(5);assert.equal(c.stop,'KACCPT');c.submit([]);
        assert.equal(c.words.getUint16(0x500),36);
        const before=c.memory.slice();
        c.run(5);assert.equal(c.pc,0x304);
        assert.match(c.stop,/scrittura su disco bloccata/);
        assert.deepEqual(c.memory,before);
        """)

    def test_search_and_close_read_only(self):
        self.run_js("""
        (async()=>{
          const c=configured([0x22,65,255,0, 0x24,65,255,80,
            0x20,1,255,8, 0x20,1,255,9, 0xe3,81,0,0, 0xe3,81,0,0, 0xe3,81,0,0]);
          const w=c.words,m=c.memory,i=0x400;
          m.fill(0,i,i+128);m.set([68,128,4,64],0x44);
          const entry={name:'TEST',position:8,length:3,size:12,first:129,last:129,
                       label:new Uint8Array(128).fill(64)};
          const data=Uint8Array.from('X01Y03Z03W04',x=>CP037.indexOf(x));
          c.disk={entries:new Map([['TEST',entry]]),read:async(name,a,n)=>data.slice(a,a+n)};
          m.set(Array.from('TEST ',x=>CP037.indexOf(x)),0x380);
          w.setUint16(i+0x14,0x380);w.setUint16(i+0x18,0x602);
          w.setUint16(i+0x4c,0xb050);w.setUint16(i+12,0x800);
          w.setUint16(0x150,0x500);m.set([0,2,0,2,0xf0,0xf3],0x500);
          c.run(2);await c.finishRead();
          assert.equal(w.getUint16(i+0x68),2);
          assert.equal(decodeText(m.slice(0x800,0x803)),'Y03');
          c.step();await c.finishRead();c.step();
          assert.equal(w.getUint16(i+12),0x800);
          assert.equal(decodeText(m.slice(0x800,0x803)),'Z03');
          c.step();assert.equal(c.files.size,0);
          c.step();assert.equal(c.files.size,0);
          assert.throws(()=>c.step(),/Chiusura senza archivio/);
          assert.equal(m[i+0x13]&128,0);assert.equal(m[0x45]&2,0);
          assert.equal(decodeText(data),'X01Y03Z03W04');
        })().catch(err=>{console.error(err);process.exitCode=1;});
        """)

    def test_conditional_display_and_rewind(self):
        self.run_js("""
        const c=configured([]);
        c.words.setUint16(0xf9,0x340);c.words.setUint16(0x340,0x380);
        c.words.setUint16(0xac,0x410);c.memory.set([0xc1,0xc2],0x410);
        c.memory.set([255,15,0xd2, 15,0x64,0xb3,1,1,131,15,0x71,129,15,0x24,0xb3,
                      15,0x44,0xb3,1,129,15,4,0xb3,15,0xe3],0x380);
        c.pauseDetails=true;
        c.memory[262]=16;c.previewFormat(0);
        assert.equal(c.form.readOnlyPage,true);assert.equal(c.form.fields.length,0);
        assert.match(c.display(),/AB/);
        c.memory[262]=0;c.previewFormat(0);
        assert.equal(c.form.fields.length,1);assert.equal(c.form.fields[0].offset,0);
        """)

    def test_signed_shift_and_flag_warning(self):
        self.run_js("""
        const c=configured([0x1d,0x22,2,0x20, 0x11,0xf1,2,16, 1,0xf1,3,16]);
        c.storeDecimal(2,-32n);c.step();assert.equal(c.decimal(0x22),-3200n);
        c.memory.fill(64,0x200,0x20f);c.memory[0x20f]=58;
        assert.throws(()=>c.step(),/decimale/);
        c.disk={};c.step();assert.match(c.numericWarning,/3A/);
        assert.equal(c.decimal(0xf1),9n);
        assert.throws(()=>c.decimal(2),/decimale/);
        """)

    def test_panel(self):
        page = (ROOT/'emulator/panel.html').read_text()
        script = page.split('<script>')[1].split('</script>')[0].replace('/*CORE*/','')
        self.run_js("""
        const elements={};
        const listeners={};
        const window={addEventListener:(key,handler)=>listeners[key]=handler};
        class Element {
          constructor(){this.style={};}
          setAttribute(key,value){this[key]=value;}
          focus(){} select(){} add(){} append(){} replaceChildren(first){this.value=first?.value;}
        }
        const Option=class {constructor(label,value){this.value=value;}};
        const document={getElementById:id=>elements[id]??=new Element(),
                        addEventListener:window.addEventListener,querySelector:()=>null,
                        createElement:()=>new Element()};
        function requestAnimationFrame(){}
        """ + script + """
        assert.equal(asking,true);
        assert.equal(paperText(),'');
        cpu=start('CIAO');el('printScreen').hidden=false;
        cpu.video.set([0xc1,39,0xc2,0xc3,32,0xc4]);
        globalThis.onbeforeprint();
        const lines=el('paper').textContent.split('\\n').slice(2,26);
        assert.equal(lines.length,24);
        assert.ok(lines.every(line=>line.length===80));
        assert.equal(lines[0].slice(0,6),'A    D');
        globalThis.onafterprint();assert.equal(el('paper').textContent,'');
        cpu=null;el('printScreen').hidden=true;
        el('pname').value='uno';el('device').value='4400';launch();
        assert.equal(asking,true);assert.match(el('notice').textContent,/4000/);
        el('device').value='4000';el('partition').value='1';launch();
        assert.equal(asking,true);assert.match(el('notice').textContent,/vuota/);
        el('partition').value='';el('pname').value='ASSENTE';launch();
        assert.match(el('notice').textContent,/assente/);
        for(const name of ['UNO','DUE','VIAIBM','UNO']){
          el('pname').value=name.toLowerCase();
          document.onkeydown({key:'Enter',target:{id:'pname'},preventDefault(){}});
          assert.ok(!asking && running);assert.equal(cpu.count,0);
          assert.equal(cpu.display().trim(),'');
          attempt(()=>cpu.run(70000));
          assert.ok(asking && !running);assert.equal(el('pname').value,'');
          assert.equal(cpu.stop,name==='VIAIBM'?'CALL CFLOAD01':'LOAD');
        }
        el('program').value='SHOW';el('debug').onclick();
        attempt(()=>cpu.run(7));assert.equal(cpu.writes,7);
        el('reset').onclick();assert.equal(cpu.count,0);
        el('step').onclick();assert.equal(cpu.count,1);
        el('program').value='UNO';el('program').onchange();
        el('step').onclick();el('advance').onclick();el('step').onclick();
        assert.equal(cpu.stop,'LOAD');
        el('run').onclick();assert.equal(cpu.count,0);
        assert.equal(running,true);
        mounted={jobs:new Map()};diagnostic={name:'TEST'};
        cpu.disk={};cpu.stop='LOAD';cpu.pending=null;
        const calls=[];
        globalThis.printPanel5288=async()=>{calls.push(systemJob);return 'Annullato';};
        el('autoPrint').checked=true;
        cpu.printers.set('8001',{address:'8001',pages:[['C']]});
        cpu.printers.set('8000',{address:'8000',pages:[['A'],['B']]});
        rememberPrints();rememberPrints();
        cpu.stop='WRT · scrittura su disco bloccata';
        cpu.printers.set('8000',{address:'8000',pages:[['D']]});rememberPrints();
        cpu.stop='LOAD';el('autoPrint').checked=false;
        cpu.printers.set('8000',{address:'8000',pages:[['E']]});rememberPrints();
        setTimeout(()=>{
          assert.equal(calls.length,1);
          assert.deepEqual(calls[0].pages,['A','B','C']);
          assert.equal(systemJob,null);
        },20);
        """)
