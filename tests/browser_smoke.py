"""Optional integration check using a local playwright-core installation and Chromium."""

import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread

from tests.simulate import simulate
from town.loop import TownLoop
from town.record import Record
from town.web import TownServer

SCRIPT = """
const { chromium } = require("playwright-core");
(async () => {
  const browser = await chromium.launch({headless:true});
  try {
    for (const width of [1280,390]) {
      const page = await browser.newPage({viewport:{width,height:850}});
      const errors = [];
      page.on('pageerror', err => errors.push(err.message));
      page.setDefaultTimeout(5000);
      await page.goto(process.argv[1], {waitUntil:"domcontentloaded"});
      await page.locator('#feed .entry').first().waitFor();
      const publicView=await page.evaluate(()=>fetch('/api/view?viewer=').then(r=>r.json()));
      if(publicView.viewer!==''||publicView.events.some(e=>e.private)||publicView.town.people.some(p=>p.instructions)) throw Error('private data in public response');
      await page.locator('#pause').click();
      await page.locator('#pause[aria-label=Resume]').waitFor();
      await page.locator('#pause').click();
      await page.locator('#pause[aria-label=Pause]').waitFor();
      await page.locator('#viewer').selectOption('');
      await page.waitForFunction(()=>location.hash.includes('viewer=')&&document.querySelector('#feed .entry')&&!document.querySelector('#feed .private'));
      await page.locator('#viewer').selectOption('*');
      await page.locator('#feed .private').first().waitFor();
      for(const section of ['map','households','laws','elections','factions','justice','resources','environment','contracts','institutions','timeline','statistics','search','saved','system','relations']){
        await page.evaluate(k=>location.hash=k,section);
        await page.waitForFunction(k=>document.querySelector('#navigation [aria-current]')?.hash==='#'+k&&document.querySelector('#page>*'),section);
        if(await page.evaluate(()=>document.body.scrollWidth>innerWidth||!document.querySelector('#error').hidden)) throw Error('layout or loading error on '+section);
      }
      for (const layer of ['bonds','groups','close']) await page.selectOption('#graph-layer', layer);
      if(!await page.locator('.tie-edge').count()) throw Error('no close ties');
      await page.evaluate(()=>location.hash='residents');
      await page.locator('.resident-ledger td').first().waitFor();
      const aligned = await page.locator('.resident-ledger table').evaluate(table=>{
        const left=node=>{
          const range=document.createRange();
          range.selectNodeContents(node);
          return range.getBoundingClientRect().left;
        };
        return [...table.tHead.rows[0].cells].slice(0,-1).every((th,i)=>
          [...table.tBodies[0].rows].every(row=>Math.abs(left(th.querySelector('button'))-left(row.cells[i]))<1));
      });
      if(!aligned) throw Error('Resident column alignment');
      await page.locator('.person-name-line button:visible').first().click();
      for (const [tab, title] of [['mind','Emotions and history'],['choices','Decisions and consequences'],['society','Relationships and reputation']]) {
        await page.locator('[data-tab="'+tab+'"]').click();
        await page.getByText(title,{exact:true}).waitFor();
        if (await page.locator('#bio-body').evaluate(b=>b.scrollWidth>b.clientWidth+1)) throw Error('overflow '+tab);
        if(tab === 'mind') {
          await page.locator('.psy-panel select').selectOption('emotions|anger');
          await page.locator('.psy-panel input').first().fill('work');
        }
        if(tab === 'choices') await page.locator('.psy-row summary').first().click();
        if(tab === 'society') await page.locator('.psy-panel .psy-panel summary').first().click();
      }
      if(errors.length) throw Error(errors.join(','));
      console.log('Passed ' + width);
      await page.close();
    }
  } finally { await browser.close(); }
})().catch(e=>{console.error(e);process.exitCode=1});
"""

if __name__ == "__main__":
    with TemporaryDirectory() as folder:
        db = Path(folder) / "demo.db"
        simulate(1, 12, db)
        with TownServer(0, TownLoop(), lambda: Record(db)) as server:
            Thread(target=server.serve_forever, daemon=True).start()
            try:
                subprocess.run(["node", "-e", SCRIPT, f"http://127.0.0.1:{server.server_port}"], check=True)
            finally:
                server.shutdown()
