// Regression: exercise actual AI form handlers in a minimal DOM harness.
const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const vm=require('node:vm');
const source=fs.readFileSync('static/studio.js','utf8');
const start=source.indexOf('let aiProposal=null');
function harness(fails){
 const elements=new Map();
 const $=id=>{if(!elements.has(id))elements.set(id,{value:'',checked:false,disabled:false,hidden:false,textContent:'',classList:{toggle(){}},addEventListener(){},showModal(){},close(){}});return elements.get(id)};
 const current={version:1,name:'Financeiro',nodes:[{id:'start'}],edges:[]};
 let request;
 const ctx={$,graph:current,inventory:[{file:'a.xlsx',sheets:[{name:'Dados'}]}],running:false,scanning:false,options(){},message(){},api:async(action,data)=>{request=data;if(fails)throw Error('API indisponível');return {graph:current,operations:1,files:1,changes:1,overwrites:0}}};
 vm.createContext(ctx);
 // Use just the AI builder section and Copilot handler, not unrelated UI initialization.
 const section=source.slice(start,source.indexOf("\n\n",source.indexOf("$('aiApply').onclick",start)));
 vm.runInContext(section+'\n'+source.split('\n').find(l=>l.startsWith("$('copilotMode').onchange=")),ctx);
 $('path').value='/demo';$('aiOpen').onclick();
 $('aiModel').value='test';$('aiPrompt').value='Alterar nome';$('aiKey').value='fake';$('aiConsent').checked=true;
 return {$,current,request:()=>request};
}
for(const fails of [false,true])test('Copilot unlocks after '+(fails?'failure':'success'),async()=>{
 const h=harness(fails),$=h.$;
 const promise=$('aiGenerate').onclick();
 assert.equal($('copilotMode').disabled,true);
 await promise;
 assert.equal($('copilotMode').disabled,false);
 $('aiOpen').onclick();
 assert.equal($('copilotMode').disabled,false);
 $('copilotMode').checked=true;$('copilotMode').onchange();
 assert.equal($('aiConsent').checked,false);
 assert.equal($('aiGenerate').textContent,'Aprimorar fluxo com IA');
 $('aiConsent').checked=true;await $('aiGenerate').onclick();
 assert.equal(h.request().current_graph,h.current);
 assert.equal($('copilotMode').disabled,false);
});
