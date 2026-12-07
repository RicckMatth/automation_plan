const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const html=fs.readFileSync('static/studio.html','utf8');
const js=fs.readFileSync('static/studio.js','utf8');
test('non-modal copilot and all static controls exist once',()=>{
 const ids=Array.from(html.matchAll(/\bid="([^"]+)"/g),m=>m[1]);
 assert.equal(ids.length,new Set(ids).size);
 assert.match(html,/<aside id="copilotDialog"[^>]+hidden/);
 assert.doesNotMatch(html,/<dialog id="copilotDialog"/);
 assert.doesNotMatch(js,/\$\('copilotDialog'\)\.(showModal|close)\(/);
 for(const m of js.matchAll(/\$\('([^']+)'\)/g))assert.ok(ids.includes(m[1]),'Missing control: '+m[1]);
 assert.match(html,/id="chatSettingsPanel"[^>]+hidden/);
});
