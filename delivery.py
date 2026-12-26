"""HTTP delivery for the bundled application. Only web/ is public."""
import gzip
import os
from functools import lru_cache
from pathlib import Path
from fastapi.responses import Response
from fastapi.staticfiles import StaticFiles
from starlette.datastructures import Headers, MutableHeaders
from starlette.middleware.gzip import GZipMiddleware

@lru_cache(maxsize=40)
def packed(path,etag):
    return gzip.compress(Path(path).read_bytes(),compresslevel=5,mtime=0)

class Assets(StaticFiles):
    async def get_response(self,path,scope):
        res=await super().get_response(path,scope)
        if res.status_code in (200,304):
            ext=Path(path).suffix
            res.headers['Cache-Control']='public, max-age=86400' if ext in ('.bin','.woff2','.webp','.jpg') else 'no-cache'
            if ext in ('.json','.js','.css') and res.status_code==200 and int(res.headers.get('Content-Length','0'))>1024:
                res.headers['Vary']='Accept-Encoding'
                if 'gzip' in Headers(scope=scope).get('accept-encoding','').lower():
                    from starlette.concurrency import run_in_threadpool
                    data=await run_in_threadpool(packed,res.path,res.headers['etag'])
                    headers={k:v for k,v in res.headers.items() if k not in ('content-length','accept-ranges')}
                    headers['content-encoding']='gzip'
                    return Response(data if scope['method']!='HEAD' else b'', headers={**headers,'Content-Length':str(len(data))})
        return res

class Delivery:
    def __init__(self,app):
        self.app=app
        self.gzip=GZipMiddleware(app,minimum_size=1536,compresslevel=4)
    async def __call__(self,scope,receive,send):
        if scope['type']!='http':
            return await self.app(scope,receive,send)
        path=scope['path']
        if scope['method']=='POST' and path=='/api/reports/selection.pdf':
            # Cap even chunked requests before FastAPI builds a JSON object.
            chunks=bytearray()
            while True:
                event=await receive()
                if event['type']=='http.disconnect':return
                chunks.extend(event.get('body',b''))
                if len(chunks)>180000:
                    return await Response('Selection too large',status_code=413)(scope,receive,send)
                if not event.get('more_body'):break
            original=receive
            async def body():
                nonlocal chunks
                if chunks is None:return await original()
                data=bytes(chunks);chunks=None
                return {'type':'http.request','body':data,'more_body':False}
            receive=body
        async def secure(event):
            if event['type']=='http.response.start':
                h=MutableHeaders(scope=event)
                h['X-Content-Type-Options']='nosniff'
                h['Referrer-Policy']='strict-origin-when-cross-origin'
                h['Content-Security-Policy']="frame-ancestors 'self'; object-src 'none'; base-uri 'self'"
                if path=='/health' or (path.startswith('/api/') and path!='/api/water-index'):
                    h['Cache-Control']='no-store'
            await send(event)
        handler=self.gzip if path.startswith('/api/') and not path.endswith('.pdf') else self.app
        await handler(scope,receive,secure)
