import 'fake-indexeddb/auto';
import test,{beforeEach} from 'node:test';
import assert from 'node:assert/strict';
import {normalizeTranscript,textSha256} from '../core.js';
import {transact,queueTranscript,rows,summary,acknowledgeTranscript,clearSynced,transcriptMetadataById} from '../store.js';
const source={url:'https://skillbuilder.aws/cds/12345678-1234-1234-1234-123456789abc/index.html#/lessons/lesson-2',title:'Publisher lesson'};
async function transcript(id='one',text='The publisher explains cloud availability zones and fault tolerance.\n\nA second paragraph preserves its boundary.'){
 return {id,source,video_key:'a'.repeat(64),text,sha256:await textSha256(text),observed_at:'2026-12-01T01:00:00.000Z',language:'en',extractor:'rise-accordion-v1'};
}
beforeEach(async()=>transact(['settings','transcripts','transcriptMeta'],'readwrite',tx=>{for(const name of ['settings','transcripts','transcriptMeta'])tx.objectStore(name).clear();}));
test('publisher normalization preserves paragraph boundaries and NFC while rejecting invalid/oversized text',()=>{
 assert.equal(normalizeTranscript('  Cafe\u0301 explains cloud infrastructure and availability. \r\n\r\n This  is the second paragraph. '),'Café explains cloud infrastructure and availability.\n\nThis is the second paragraph.');
 for(const bad of ['short','a'.repeat(200001),'汉'.repeat(150000),'x'.repeat(50)+'\0','x'.repeat(50)+'\ud800'])assert.throws(()=>normalizeTranscript(bad));
});
test('immutable transcript retry, source/video/text version dedup and retained ACK metadata',async()=>{
 const data=await transcript();assert.equal((await queueTranscript(data,'epoch')).saved,true);
 assert.deepEqual(await queueTranscript(data,'epoch'),{saved:false,id:'one',acked:false,canonicalId:undefined});
 const alias=await queueTranscript({...data,id:'two',source:{...source,title:'Same lesson renamed'}},'epoch');assert.equal(alias.id,'one');assert.equal(alias.saved,false);
 await assert.rejects(queueTranscript({...data,language:'fr'},'epoch'),/Conflicting/);
 await queueTranscript(await transcript('changed',data.text+' New publisher material.'),'epoch');
 await queueTranscript({...data,id:'other-video',video_key:'b'.repeat(64)},'epoch');
 await queueTranscript({...data,id:'other-epoch'},'new-epoch');assert.equal((await rows('transcripts')).length,4);
 await acknowledgeTranscript('one','canonical-server-id');await acknowledgeTranscript('one','canonical-server-id');
 await clearSynced();assert.equal((await rows('transcripts')).some(r=>r.id==='one'),false);assert.equal((await rows('transcripts')).length,3);
 const retry=await queueTranscript({...data,id:'after-clear'},'epoch');assert.equal(retry.acked,true);assert.equal(retry.id,'one');assert.equal(retry.canonicalId,'canonical-server-id');
 assert.equal((await summary()).pendingTranscripts,3);const meta=await transcriptMetadataById('one');assert.equal(JSON.stringify(meta).includes(data.text),false);assert.equal(meta.byteLength,0);
});
test('transcript queue count/byte ceilings refuse new text without discarding unsynced evidence',async()=>{
 const first=await transcript();await queueTranscript(first,'epoch',{maxBytes:200,maxCount:1});
 await assert.rejects(queueTranscript(await transcript('second',first.text+' More details.'),'epoch',{maxBytes:200,maxCount:1}),/storage is full/);
 await assert.rejects(queueTranscript(await transcript('third',first.text+' More details.'),'epoch',{maxBytes:20}),/storage is full/);
 assert.equal((await rows('transcripts')).length,1);assert.equal((await summary()).pendingTranscripts,1);
 await assert.rejects(queueTranscript({...first,id:'checksum',sha256:'b'.repeat(64)},'epoch'),/checksum/);
});

test('large YouTube text coexists with original AWS event/image/transcript evidence without a schema upgrade',async()=>{
 const store=await import('../store.js'),core=await import('../core.js');await store.saveSetting('binding',{epoch:'same-workspace'});const aws=await transcript('aws-original');await queueTranscript(aws,'same-workspace');
 const ytText=normalizeTranscript('[0:00] '+('Caption 漢🙂. '.repeat(50000).trim())+'\n\n[13:46:23] Final caption.','youtube-transcript-panel-v1');const yt={...aws,id:'yt-long',source:{url:'https://www.youtube.com/watch?v=7HKot-brXFE',title:'Video'},extractor:'youtube-transcript-panel-v1',text:ytText,sha256:await textSha256(ytText),video_key:await textSha256('https://www.youtube.com/watch?v=7HKot-brXFE')};await queueTranscript(yt,'same-workspace');
 assert.equal((await store.database()).version,2);assert.deepEqual((await store.transcriptById('aws-original')).data,aws);assert.equal((await summary()).pendingTranscripts,2);assert.equal((await store.transcriptById('yt-long')).data.text,ytText);await acknowledgeTranscript('yt-long','canonical-yt');await clearSynced();assert.deepEqual((await store.transcriptById('aws-original')).data,aws);assert.equal((await summary()).pendingTranscripts,1);assert.deepEqual(await store.setting('binding'),{epoch:'same-workspace'});
});
