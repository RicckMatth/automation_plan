'use strict';
const {test}=require('node:test');
const assert=require('node:assert/strict');
const http=require('node:http');
const fs=require('node:fs');
const path=require('node:path');
const {chromium}=require('playwright');
const staticDir=path.resolve('static');
const server=http.createServer((req,res)=>{
 const route=new URL(req.url,'http://localhost').pathname;
 if(route==='/api/session'){res.setHeader('Content-Type','application/json');return res.end(JSON.stringify({token:'fixture'}));}
 const file=route==='/studio'?'studio.html':route.startsWith('/static/')?route.slice(8):'';
 if(!file||!['studio.html','studio.js','studio.css','studio-theme.css'].includes(file)){res.writeHead(404);return res.end();}
 res.setHeader('Content-Type',file.endsWith('.js')?'text/javascript':file.endsWith('.css')?'text/css':'text/html');
 res.end(fs.readFileSync(path.join(staticDir,file)));
});
test('Copilot is non-modal, supports configuration, stale rejection and undo',async()=>{
 await new Promise(resolve=>server.listen(0,'127.0.0.1',resolve));
 let browser;
 try{
  browser=await chromium.launch({headless:true});
  const page=await browser.newPage({viewport:{width:1440,height:900}});
  const errors=[];page.on('pageerror',e=>errors.push(e.message));page.on('dialog',d=>d.accept());
  let captured=null,release=null,delay=false,joinRequest=null;
  await page.route('**/api/studio',async route=>{
   const d=route.request().postDataJSON();
   if(d.action==='scan')return route.fulfill({json:{files:[{file:'a.xlsx',sheets:[{name:'Dados',rows:3,columns:2}]},{file:'b.xlsx',sheets:[{name:'Pagamentos',rows:3,columns:2}]}]}});
   if(d.action==='join_preview'){joinRequest=d.operation;return route.fulfill({json:{left_rows:2,right_rows:2,matched_pairs:4,left_only:0,right_only:0,output_rows:4,many_to_many_keys:1,left_duplicate_keys:1,right_duplicate_keys:1,left_missing_key:0,right_missing_key:0,output_cells:35,suggestions:[{left:'A',right:'B',label:'Código'}],repeated_matched_keys:1,blocked:d.operation.duplicates==='reject'}});}
   if(d.action==='ai_build'){
    captured=d;
    if(delay)await new Promise(resolve=>{release=resolve;});
    const g=JSON.parse(JSON.stringify(d.current_graph));g.name='Proposta testada';
    return route.fulfill({json:{graph:g,operations:1,files:1,changes:2,overwrites:0,comparison:{before_name:d.current_graph.name,after_name:g.name,unchanged:1,removed:[],added:[],sequence_changed:false}}});
   }
   if(d.action==='run')return route.fulfill({json:{id:'demo'}});
   if(d.action==='status')return route.fulfill({json:{id:'demo',status:'review',phase:'aguardando aprovação',nodes:{},changes:[],files:[],plan:{operations:[]},catalog:[],validation:{passed:true,checked:0,recomputed:0,pending:0,overwrites:0,errors:[],warnings:[]},ai_status:'idle',live:{total:1,completed:1,changes:0,calculated:0,current:null,events:[],elapsed_ms:10}}});
   return route.fulfill({status:400,json:{error:'Unexpected '+d.action}});
  });
  const loc=id=>page.locator('#'+id);
  await page.goto('http://127.0.0.1:'+server.address().port+'/studio');
  assert.equal(await loc('sectionLibrary').evaluate(e=>e.open),false);
  assert.equal(await loc('sectionSource').evaluate(e=>e.open),true);
  assert.equal(await loc('sectionTemplates').evaluate(e=>e.open),false);
  await loc('sectionTemplates').locator('summary').click();assert.ok(await loc('cleanTemplate').isVisible());await loc('sectionTemplates').locator('summary').click();
  await loc('scan').waitFor();await loc('path').fill('/demo');await loc('scan').click();
  await page.waitForFunction(()=>document.getElementById('inventoryText').textContent.includes('2 arquivo'));
  await loc('sectionSource').locator('summary').click();assert.equal(await loc('path').isVisible(),false);
  await loc('sectionSource').locator('summary').click();assert.equal(await loc('path').inputValue(),'/demo');
  assert.match(await loc('inventoryText').innerText(),/2 arquivo/);
  await loc('joinOpen').click();
  await loc('joinLeftRange').fill('A2:B3');await loc('joinRightRange').fill('A2:B3');
  await loc('joinLeftKeys').fill('A, B');await loc('joinRightKeys').fill('B, A');
  await loc('joinPreview').click();
  await page.waitForFunction(()=>document.getElementById('joinStatus').textContent.includes('bloqueada'));
  assert.equal(await loc('joinApply').isDisabled(),true);
  await loc('joinDuplicates').selectOption('expand');await loc('joinPreview').click();
  await page.waitForFunction(()=>!document.getElementById('joinApply').disabled);
  assert.deepEqual(joinRequest.left.keys,['A','B']);assert.deepEqual(joinRequest.right.keys,['B','A']);
  await loc('joinApply').click();assert.equal(await loc('joinDialog').isVisible(),false);
  assert.equal(await loc('title').inputValue(),'Cruzamento de planilhas');
  await loc('copilotOpen').click();
  assert.ok(await loc('copilotDialog').isVisible());
  assert.equal(await loc('chatSettingsPanel').isVisible(),false);
  assert.equal(await page.locator('dialog[open]').count(),0);
  const canvas=await loc('canvas').boundingBox(),panel=await loc('copilotDialog').boundingBox();
  assert.ok(canvas.width>200);assert.ok(canvas.x+canvas.width<=panel.x+2,'docked panel overlays canvas');
  await loc('sectionLibrary').locator('summary').click();
  await page.locator('#palette .type-operation').click();
  assert.match(await loc('count').innerText(),/4 nós/);
  await loc('title').fill('Fluxo de teste');await loc('title').press('Tab');
  assert.match(await loc('chatScope').innerText(),/Fluxo de teste/);
  await loc('chatPrompt').fill('Mude o nome');
  await loc('chatSend').click();
  assert.ok(await loc('chatSettingsPanel').isVisible());
  await loc('chatModel').fill('modelo-teste');await loc('chatKey').fill('SECRET_FIXTURE');
  await loc('chatConsent').check();await loc('chatSettingsDone').click();await loc('chatSend').click();
  await loc('chatDiff').waitFor({state:'visible'});
  assert.equal(captured.key,'SECRET_FIXTURE');assert.equal(captured.current_graph.name,'Fluxo de teste');
  assert.equal(await loc('title').inputValue(),'Fluxo de teste');assert.equal(await loc('chatKey').inputValue(),'');
  await loc('chatApply').click();assert.equal(await loc('title').inputValue(),'Proposta testada');
  await loc('chatUndo').click();assert.equal(await loc('title').inputValue(),'Fluxo de teste');
  delay=true;
  await loc('chatPrompt').fill('Outra proposta');await loc('chatSend').click();await loc('chatConsent').check();await loc('chatSettingsDone').click();await loc('chatSend').click();
  await page.waitForFunction(()=>document.getElementById('chatSend').getAttribute('aria-busy')==='true');
  for(let i=0;i<100&&!release;i++)await new Promise(r=>setTimeout(r,20));
  assert.ok(release,'request did not start');
  await loc('title').fill('Editado enquanto consulta');await loc('title').press('Tab');release();
  await page.waitForFunction(()=>document.getElementById('chatSend').getAttribute('aria-busy')==='false');
  assert.equal(await loc('chatDiff').isVisible(),false);assert.equal(await loc('title').inputValue(),'Editado enquanto consulta');
  assert.match(await loc('chatMessages').innerText(),/descartada/);
  await loc('chatMinimize').click();assert.equal(await loc('copilotDialog').isVisible(),false);
  await loc('copilotOpen').click();assert.ok(await loc('copilotDialog').isVisible());assert.match(await loc('chatMessages').innerText(),/descartada/);
  await loc('chatPin').click();assert.equal(await loc('chatPin').getAttribute('aria-pressed'),'false');
  await loc('chatPin').click();
  const width=Number(await loc('chatResize').getAttribute('aria-valuenow'));await loc('chatResize').press('ArrowLeft');assert.equal(Number(await loc('chatResize').getAttribute('aria-valuenow')),width+20);
  const prefs=await page.evaluate(()=>JSON.stringify(localStorage));assert.ok(!prefs.includes('SECRET_FIXTURE'));assert.ok(!prefs.includes('Outra proposta'));
  await loc('executionOpen').click();assert.ok(await loc('executionDialog').isVisible());await loc('execClose').click();assert.ok(await loc('copilotDialog').isVisible());
  await page.setViewportSize({width:390,height:844});assert.ok(await loc('copilotDialog').isVisible());assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth+1),true);
  assert.deepEqual(errors,[]);
 }finally{if(browser)await browser.close();await new Promise(resolve=>server.close(resolve));}
});
