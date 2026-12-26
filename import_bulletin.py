"""Refresh weekly data from an official CWC PDF link when index rendering is unavailable."""
import sys
import re
from contextlib import closing
import json
import time
from observatory.network import WEEK_RE,weekly,download
from observatory.service import connect,map_rows,read,merge
def update(url):
    if not re.fullmatch(WEEK_RE,url):
        raise ValueError('Only an official rsms.cwc.gov.in weekly bulletin PDF link is accepted.')
    observations=weekly(download(url,24))
    batch=map_rows('weekly',url,observations.values())
    previous=read('weekly')[2]
    merged=merge(previous,batch)
    with closing(connect()) as cx:
        cx.execute('INSERT OR REPLACE INTO cache VALUES (?,?,?,?)',('weekly',time.time(),'checked',json.dumps(merged,allow_nan=False)))
        cx.execute('INSERT OR REPLACE INTO last_ok VALUES(?,?)',('weekly',time.time()))
        cx.commit()
    print('Matched',len(batch),'reservoirs from',max(r['issue'] for r in observations.values()))
if __name__=='__main__':
    if len(sys.argv)!=2:raise SystemExit('Pass the official bulletin PDF link as the only argument.')
    update(sys.argv[1])
