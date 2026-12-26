"""Verify station results and build the website data directory."""
from pathlib import Path
import csv,json,gzip,statistics,math,sys
here=Path(__file__).resolve().parent
folder=here/'output'
dest=Path(sys.argv[1]) if len(sys.argv)>1 else here.parent/'web/data'
dest.mkdir(exist_ok=True,parents=True)
sites=json.loads((here/'data/registry.json').read_text())
manual={u.split('/')[-1].split('_')[4]:u for u in (here/'data/manual_urls.txt').read_text().splitlines() if '2026_2030' in u}
raj='https://nwdp.nwic.gov.in/dataset/2e71fda7-8a88-4d01-8541-ef5067ed66c9/resource/2e5b6379-93e2-4958-8544-a5844d62c65a/download/rwl_tel_hr_rajasthan_sw_999_2026_2030.csv'
old=json.loads((here/'data/cwc.json').read_text())
for k,s in sites.items():
    s['url']=manual[s['part']] if s.get('part') else raj if s['src']=='Rajasthan SW' else old[k]['source']
cross=json.loads((folder/'crossings.json').read_text())
def encode(a):return json.dumps(a,separators=(',',':'),allow_nan=False).encode()
with (dest/'scores.csv').open('w',newline='',encoding='utf-8-sig') as f:
    w=csv.writer(f)
    w.writerow(['Station ID','Name','State','District','Source','Method','Subset','Hours','MAE cm','Baseline cm','RMSE cm','Baseline RMSE cm','95th absolute error cm','Baseline 95th cm'])
    for k,d in sites.items():
        p=folder/(k+'.json')
        if not p.exists():continue
        obj=json.loads(p.read_text())
        info=obj['info']
        rows=obj['rows']
        assert all(a[0]<b[0] for a,b in zip(rows,rows[1:]))
        assert info['metrics']['all'][0][0]==len(rows)
        assert abs(statistics.mean(abs(r[3]-r[2])*100 for r in rows)-info['metrics']['all'][0][1])<.001
        if k in cross: obj['cross']=cross[k]
        delay=folder/(k+'-delay.json')
        if delay.exists():obj['delays']=json.loads(delay.read_text())
        for group,(a,b) in info['metrics'].items():
            w.writerow([k,d['name'],d['state'],d['district'],d['src'],info['method'],group,a[0],a[1],b[1],a[2],b[2],a[3],b[3]])
        a,b=info['metrics']['all']
        d.update(method=info['method'],n=a[0],mae=a[1],base=b[1],flags=info['flagged'])
        (dest/(k+'.bin')).write_bytes(gzip.compress(encode(obj),compresslevel=4,mtime=0))
(dest/'stations.json').write_bytes(encode(sites))
print(len(sites),'records',sum('method' in d for d in sites.values()),'tests',sum(d.get('n',0) for d in sites.values()),'hours')
# Weighted results use the station metrics reported to 0.001 cm.
def aggregate(path,subset,label):
    with path.open(encoding='utf-8-sig') as f:
        data=[r for r in csv.DictReader(f) if r['Subset']==subset and int(r['Hours'])]
    hours=sum(int(r['Hours']) for r in data)
    return [label,hours]+[sum(float(r[c])*int(r['Hours']) for r in data)/hours for c in ['MAE cm','Baseline cm']]
summaries=[aggregate(dest/'scores.csv',s,l) for s,l in [('all','All screened hours'),('rising','Rising hours'),('monsoon','June to September')]]
summaries.append(aggregate(dest/'unfiltered.csv','all','First run before range check'))
(dest/'network.json').write_bytes(encode(summaries))
