'use strict';
// Offline test of the same index used in both browser searches.
const assert=require('node:assert/strict');
const {create,exact}=require('../web/dams.js');
const {records}=require('../web/data/dams.json');
const search=create(records);
assert.equal(records.length,6814);
assert.equal(search('').length,6814);
for(const d of records){
  assert.deepEqual(search(d.pic.toLowerCase()),[d]);
  const all=search(d.name+' Dam');
  assert(all.includes(d),'Missing name '+d.name+' · '+d.pic);
  assert(exact(all[0],d.name),'Unexpected top result for '+d.name);
  for(const alias of d.aliases)assert(search(alias).includes(d),alias);
}
for(const [q,pic] of Object.entries({
  'KRS Dam':'KA06HH0020','Krishna Raja Sagar':'KA06HH0020','Sardar Sarovar Dam':'GJ04VH0630',
  'Mullaperiyar':'TN255HH0144','Tehri dam':'UA34VH0012','Banasura Sagar':'KL29HH0044',
  'Hirakud Dam':'OR10HH0003','Jawai Dam':'RA11HH0039','Polavaram':'AP652HH0184',
  'Nagarjunasagar':'TL47VH0057','टिहरी बांध':'UA34VH0012'
}))assert.equal(search(q)[0].pic,pic);
assert(search('Pawana').filter(r=>r.name==='Pawana').length>=2);
assert.equal(search('nonexistent0000').length,0);
console.log('All '+records.length+' names and codes, all tagged aliases and selected queries passed.');
