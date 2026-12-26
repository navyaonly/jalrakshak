const fs=require('fs'),assert=require('node:assert/strict'),zlib=require('zlib');
const dir=process.argv[2]||'web', input=process.argv[3];
const folder=dir+'/data/';
const vm=require('node:vm');const bundle=fs.readFileSync(dir+'/research.js','utf8');const R=vm.runInNewContext(bundle.split('if(typeof module')[0]+'\nRiverModel');
const read=f=>fs.readFileSync(f,'utf8'), json=f=>JSON.parse(read(folder+f+'.json'));
const registry=json('stations');
for(const key of ['cwc0f43704266b7','cwc56f2b0c91f7a']){
 const model=json(key+'-model'),example=read(folder+key+'-example.csv');
 const replay=JSON.parse(zlib.gunzipSync(fs.readFileSync(folder+key+'.bin')));
 const issue=R.run(example,model,registry,Date.UTC(2026,11,24));
 const ts=Date.UTC(2026,0,1),hour=3600000;
 assert(Math.abs(replay.rows.find(r=>r[0]===(issue.latest-ts)/hour)[3]-issue.estimate)<1e-6);
 assert.throws(()=>R.run(example,model,registry,Date.UTC(2026,0,1)),/future/);
 assert.throws(()=>R.run(example.trim().split('\n').slice(0,3).join('\n'),model,registry),/Missing/);
 assert.throws(()=>R.run(example+'\n'+key+','+new Date(issue.latest).toISOString().slice(0,16).replace('T',' ')+',0',model,registry),/conflicting/);
 if(input){
 const {data}=R.parse(read(input),model,registry);
 const ids=Object.keys(data);
 const errors=[];
 for(const [i,a,b,c] of replay.rows){
    const reader=k=>j=>{const v=data[k].get(ts+(i-j)*hour);return v>=model.limits[k][0]&&v<=model.limits[k][1]?v:NaN};
    const h=reader(key);
    assert.equal(h(0),a);
    const x=R.features(h,ids.length>1?reader(ids.find(z=>z!==key)):null);
    const e=Math.abs(R.predict(model,x)-c);
    if(e>=1e-6)errors.push([i,e])
 }
 assert.equal(errors.length,0); console.log(key, replay.rows.length, 'historical estimates within 1e-6 m')
 }
 console.log(key, 'example, future, duplicate, incomplete checks passed')
}
