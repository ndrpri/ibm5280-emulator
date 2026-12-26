// Local macOS launcher. No listening socket. Version 0.13 uses the modal
// macOS print panel. Keep the two-click opt-in path for 0.11 and 0.12.
'use strict';
const {chromium}=require('playwright');
const {execFileSync,spawn}=require('node:child_process');
const {pathToFileURL}=require('node:url');
const {resolve,dirname}=require('node:path');
function defaultPrinter(){
  try{
    const reply=execFileSync('/usr/bin/lpstat',['-d'],{encoding:'utf8',timeout:4000});
    return reply.trim().match(/:\s*([A-Za-z0-9._-]+)$/)?.[1]||'';
  }catch{return '';}
}
async function renderJob(pages){
  if(!Array.isArray(pages) || !pages.length || pages.length>500 || pages.some(p=>
    typeof p!=='string' || p.length>9000 || p.split('\n').length>66 ||
    p.split('\n').some(line=>line.length>132)))throw Error('Dimensione tabulato non valida.');
  const browser=await chromium.launch({channel:'chrome',headless:true});
  try{
    const sheet=await browser.newPage();
    await sheet.setContent('<style>@page{size:A4 portrait;margin:12mm}body{margin:0;color:black;background:white}pre{margin:0 auto;width:132ch;font:6.5pt/1.35 "Courier New",monospace;break-after:page}pre:last-child{break-after:auto}</style>');
    await sheet.evaluate(texts=>{
      for(const text of texts){
        const paper=document.createElement('pre');paper.textContent=text;document.body.append(paper);
      }
    },pages);
    return await sheet.pdf({preferCSSPageSize:true,printBackground:true});
  }finally{await browser.close();}
}
function sendJob(queue,pdf){
  if(!queue || defaultPrinter()!==queue)throw Error('Stampante predefinita cambiata.');
  return new Promise((ok,fail)=>{
    const lp=spawn('/usr/bin/lp',['-d',queue,'-t','IBM 5288 - P1','-o','media=A4','-o','sides=one-sided','-o','print-color-mode=monochrome','-'],{stdio:['pipe','ignore','ignore']});
    lp.on('error',fail);lp.stdin.on('error',fail);
    lp.on('close',code=>code===0?ok('Tabulato inviato alla coda '+queue+'.'):fail(Error('Errore di stampa.')));
    lp.stdin.end(pdf);
  });
}
async function connectPrinter(page,url,send=sendJob){
  const queue=defaultPrinter();
  if(!queue)return;
  await page.addInitScript(queue=>{globalThis.queue5288=queue;},queue);
  let busy=false;
  await page.exposeBinding('print5288',async({frame})=>{
    if(busy || frame!==page.mainFrame() || frame.url()!==url)throw Error('Pagina non valida.');
    busy=true;
    try{
      const pages=await frame.evaluate(()=>preview?.busy && preview.ready && preview.address==='8000' &&
        document.getElementById('preview').open && navigator.userActivation.isActive?preview.pages:null);
      return await send(queue,await renderJob(pages));
    }finally{busy=false;}
  });
}
function makePanel(){
  const fs=require('node:fs');
  const dir=fs.mkdtempSync(resolve(require('node:os').tmpdir(),'ibm5288-'));
  const helper=resolve(dir,'Stampa5288');
  process.once('exit',()=>{
    try{fs.unlinkSync(helper);}catch{}
    try{fs.rmdirSync(dir);}catch{}
  });
  execFileSync('/usr/bin/clang',['-fobjc-arc','-framework','AppKit','-framework','PDFKit',
    resolve(__dirname,'print5288.m'),'-o',helper],{timeout:30000});
  return (title,pdf)=>new Promise((ok,fail)=>{
    const child=spawn(helper,[title],{stdio:['pipe','ignore','ignore']});
    child.once('error',fail);child.stdin.on('error',fail);
    child.once('close',code=>{
      if(code===0)ok('Operazione completata dal Mac.');
      else if(code===1)ok('Finestra chiusa. Tabulato disponibile per la ristampa.');
      else fail(Error('Finestra di stampa non disponibile.'));
    });
    child.stdin.end(pdf);
  });
}
async function connectPanel(page,url,show=makePanel()){
  let busy=false;
  await page.exposeBinding('printPanel5288',async({frame})=>{
    if(busy || frame!==page.mainFrame() || frame.url()!==url)throw Error('Pagina non valida.');
    busy=true;
    try{
      const job=await frame.evaluate(()=>systemJob);
      if(!job || typeof job.title!=='string' || job.title.length>140 || /[\x00-\x1f]/.test(job.title))
        throw Error('Titolo non valido.');
      const pdf=await renderJob(job.pages);
      if(frame.url()!==url || page.isClosed())throw Error('Finestra chiusa.');
      return await show(job.title,pdf);
    }finally{
      busy=false;
      if(!page.isClosed())await page.bringToFront().catch(()=>{});
    }
  });
}
function connectCopies(page,url,folder){
  // Playwright normally discards downloads at browser shutdown. Retain only
  // explicit simulator disk exports, under a fresh name in the private lab.
  page.on('download',async download=>{
    const floppy=download.suggestedFilename()==='Copia_4000.imd';
    if(page.url()!==url || (!floppy && download.suggestedFilename()!=='Copia_4400.dsk') ||
       !download.url().startsWith('blob:'))return;
    const fs=require('node:fs/promises');
    let message;
    try{
      const path=await download.path();
      const size=path?(await fs.stat(path)).size:0;
      if(floppy?size<1024 || size>2097152:size!==10027008)throw Error('Dimensione non valida.');
      const data=await fs.readFile(path);
      if(floppy?data.toString('ascii',0,3)!=='IMD' || !data.includes(26):data.readUInt32BE(768)!==0xe5d6d3f1)
        throw Error('Volume non valido.');
      const dest=resolve(folder,floppy?'Copia_4000_'+Date.now()+'.imd':'Copia_4400_'+Date.now()+'.dsk');
      await fs.writeFile(dest,data,{flag:'wx',mode:0o600});
      message='Copia salvata in '+dest;
    }catch{message='Copia non salvata. Riprova prima di chiudere.';}
    if(page.url()===url)await page.evaluate(({message,floppy})=>{
      if(mounted){mounted[floppy?'floppyInfo':'copyInfo']=message;draw();}
    },{message,floppy}).catch(()=>{});
  });
}
async function openPanel(html,dsk,imd,name,date,mode,supplement){
  const url=pathToFileURL(resolve(html)).href;
  const browser=await chromium.launch({channel:'chrome',headless:false,args:['--start-maximized'],ignoreDefaultArgs:['--enable-automation']});
  try{
    const page=await browser.newPage({viewport:null});
    if(supplement)connectCopies(page,url,dirname(resolve(supplement)));
    if(mode==='--native-print'){
      try{await connectPanel(page,url);}
      catch{console.error('Pannello macOS non disponibile. Uso la stampa del browser.');}
    }else await connectPrinter(page,url);
    await page.goto(url);
    await page.setInputFiles('#dsk',resolve(dsk));
    await page.waitForSelector('#drive:visible');
    await page.setInputFiles('#imd',supplement?[resolve(imd),resolve(supplement)]:resolve(imd));
    await page.waitForFunction(()=>mounted?.disk?.floppy?.entries?.size>0);
    await page.selectOption('#app',name);
    await page.fill('#date',date);
    await page.click('#boot');
    await page.waitForSelector('#inputs input:visible');
    await page.bringToFront();
    await page.locator('#inputs input').first().focus();
    console.log(JSON.stringify({version:await page.title(),module:await page.innerText('#heading'),native:await page.evaluate(()=>typeof printPanel5288==='function'),printer:defaultPrinter(),floppy:await page.innerText('#floppy'),focus:await page.locator('#inputs input:focus').count()}));
    page.on('close',()=>browser.close());
  }catch(e){await browser.close();throw e;}
}
module.exports={openPanel,connectPrinter,connectPanel,connectCopies,renderJob,defaultPrinter};
if(require.main===module)openPanel(...process.argv.slice(2)).catch(e=>{console.error(e.message);process.exit(1);});
