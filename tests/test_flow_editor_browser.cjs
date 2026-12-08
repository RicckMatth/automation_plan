'use strict';
const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');

test('visual flow editor ships accessible editing controls and data stages',()=>{
  const html=fs.readFileSync('static/studio.html','utf8');
  const js=fs.readFileSync('static/flow-editor.js','utf8');
  const css=fs.readFileSync('static/flow-editor.css','utf8');
  for(const type of ['read_rows','filter_rows','sum_rows','write_rows']) assert.match(js,new RegExp(type));
  for(const control of ['flowUndo','flowRedo','flowPicker','flowTestNode']) assert.match(js,new RegExp(control));
  assert.match(html,/flow-editor\.js/);
  assert.match(html,/flow-editor\.css/);
  assert.match(css,/prefers-reduced-motion/);
  assert.match(css,/@media\(max-width:850px\)/);
});
