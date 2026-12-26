"""Synthetic tests for the standalone museum reports."""
import shutil
import subprocess
import unittest

from build5288 import ROOT, bundle


@unittest.skipUnless(shutil.which('node'), 'Node.js required')
class MuseumReports(unittest.TestCase):
    def run_js(self, body):
        panel = (ROOT / 'emulator/panel.html').read_text()
        start = panel.index('const museumNames=')
        end = panel.index('async function serviceDisk(', start)
        script = bundle()+panel[start:end]+"""
        const assert=require('node:assert/strict');
        (async()=>{
        """+body+"""
        })().catch(e=>{console.error(e);process.exitCode=1;});
        """
        subprocess.run(['node'], input=script, text=True, timeout=15, check=True)

    def test_paginated_report(self):
        self.run_js("""
        const lines=Array.from({length:97},(_,i)=>String(i+1));
        const p=museumPages('test','columns',lines);
        assert.deepEqual(p.map(x=>x.length),[53,53,6]);
        assert.deepEqual(p.flatMap(x=>x.slice(5)),lines);
        assert.ok(p.every(page=>page[0].includes('FACSIMILE')));
        assert.deepEqual(museumPages('test','columns',[]),[]);
        """)

    def test_filtered_records(self):
        self.run_js("""
        const data=Uint8Array.from('ABC BAD%    DEF ',c=>CP037.indexOf(c));
        const label=new Uint8Array(128);label[122]=CP037.indexOf('%');
        const disk={entries:new Map([['TEST',{length:4,size:16,label}]]),
          read:async()=>data};
        assert.deepEqual(await museumRows(disk,'TEST',4),['ABC ','DEF ']);
        await assert.rejects(museumRows(disk,'TEST',5),/Formato inatteso/);
        label[122]=64;
        assert.deepEqual(await museumRows(disk,'TEST',4),['ABC ','BAD%','DEF ']);
        """)

    def test_report_order(self):
        self.run_js("""
        assert.deepEqual(['008','001','002','001'].sort(museumSort),
                         ['001','001','002','008']);
        assert.equal(museumSort('10','10'),0);
        assert.equal(museumNames.has('INIZIO'),false);
        for(let i=1;i<=6;i++)assert.ok(museumNames.has('DUMP'+i));
        """)
