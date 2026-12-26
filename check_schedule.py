"""Offline, deterministic check of the scheduled batch bounds."""
import tempfile,os,unittest.mock as m
from pathlib import Path
from collections import Counter
if __name__=='__main__':
    with tempfile.TemporaryDirectory() as temp:
        os.environ['JALRAKSHAK_CACHE']=temp
        import publish as p
        with m.patch.object(p.s,'work') as w,m.patch.object(p.time,'sleep'),m.patch.object(p.news,'refresh'),m.patch.object(p.news,'snapshot',return_value={'checked':0}):
            p.update()
            stats=Counter(call.args[1] for call in w.call_args_list)
            assert len({call.args[0] for call in w.call_args_list})==len(w.call_args_list)
            assert all(stats[k]==1 for k in p.schedule.regional)
            assert (stats['ffs'],stats['space'],stats['gauge'])==(32,4,2)
            p.news.refresh.assert_called_once()
            print('Upcoming batch size validated',stats)
