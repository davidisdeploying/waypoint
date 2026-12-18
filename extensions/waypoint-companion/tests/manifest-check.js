import fs from 'node:fs';
import path from 'node:path';
import assert from 'node:assert/strict';
const root=path.resolve(import.meta.dirname,'..');const manifest=JSON.parse(fs.readFileSync(path.join(root,'manifest.json'),'utf8'));
assert.equal(manifest.manifest_version,3);assert.equal(manifest.minimum_chrome_version,'116');
assert.deepEqual(manifest.host_permissions,['https://skillbuilder.aws/*','https://www.youtube.com/*','https://waypoint.example.com/*']);
const permissions=new Set(['activeTab','tabCapture','offscreen','storage','idle','alarms','sidePanel']);assert.ok(manifest.permissions.every(p=>permissions.has(p)));assert.ok(!manifest.externally_connectable);assert.ok(!manifest.web_accessible_resources);
assert.equal(manifest.background.type,'module');assert.equal(manifest.action.default_popup,undefined);
for(const file of [manifest.background.service_worker,manifest.side_panel.default_path,...manifest.content_scripts.flatMap(x=>x.js)])assert.ok(fs.statSync(path.join(root,file)).isFile());
for(const file of ['worker.js','core.js','youtube.js','observer.js','bridge.js','offscreen.js','panel.js','store.js']){const code=fs.readFileSync(path.join(root,file),'utf8');assert.ok(!/eval\s*\(|new Function\s*\(|<all_urls>|chrome\.debugger|chrome\.cookies|sk-proj-/.test(code),file);}
const bridge=fs.readFileSync(path.join(root,'bridge.js'),'utf8');assert.ok(bridge.includes("sender.id!==chrome.runtime.id"));assert.ok(!bridge.includes('window.addEventListener'));assert.ok(!bridge.includes('postMessage'));assert.ok(bridge.includes("redirect:'error'"));
console.log('Manifest, runtime references and credential-free permission boundaries passed.');
