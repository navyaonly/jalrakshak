"""A local Sentinel-2 L2A classification window. Never a water-level estimator."""
import base64,io,json,re,math
from datetime import datetime
from pathlib import Path
import zipfile
from PIL import Image,ImageDraw
from functools import lru_cache
from pyproj import Transformer
from .network import download,now,IST

SEARCH='https://earth-search.aws.element84.com/v1/search'
SHAPES=Path(__file__).with_name('boundaries.zip')
with zipfile.ZipFile(SHAPES) as z:
    mapped=set(z.namelist())
@lru_cache(maxsize=25)
def boundary(key):
    if key not in mapped:return None
    with zipfile.ZipFile(SHAPES) as z:
        return json.loads(z.read(key))
def surface(raster,geometry,project,x0,y0):
    """Count SCL pixels whose centres lie in the mapped reservoir polygon.
    A clipped footprint cannot give a whole-footprint estimate.
    """
    projected=[];left,top=raster.size;right=bottom=0
    for poly in geometry['polygons']:
        rings=[]
        for ring in poly:
            xs,ys=project(*zip(*ring))
            points=[(math.floor((x-x0)/20),math.floor((y0-y)/20)) for x,y in zip(xs,ys)]
            for x,y in points:
                left=min(left,x);top=min(top,y);right=max(right,x);bottom=max(bottom,y)
            rings.append(points)
        projected.append(rings)
    if left<0 or top<0 or right>=raster.width or bottom>=raster.height:return None
    subset=raster.crop((left,top,right+1,bottom+1))
    mask=Image.new('L',subset.size,0)
    draw=ImageDraw.Draw(mask)
    for rings in projected:
        for i,points in enumerate(rings):
            draw.polygon([(x-left,y-top) for x,y in points],fill=255 if not i else 0)
    counts=subset.histogram(mask=mask)
    total=sum(counts);clear=sum(counts[4:7])
    if total<100 or abs(total*.0004/geometry['km2']-1)>.15:return None
    return dict(km2=geometry['km2'],coverage=round(100*clear/total,2),
                water=round(counts[6]*.0004,4) if clear>=.90*total else None)
def window(feature,lat,lon,read=download,geometry=None):
    props=feature['properties']
    when=datetime.fromisoformat(props['datetime'].replace('Z','+00:00')).astimezone(IST)
    if when>now():raise ValueError('Future scene')
    epsg=props['proj:epsg']
    asset=feature['assets']['scl']
    url=asset['href']
    if not re.fullmatch(r'https://sentinel-cogs\.s3\.us-west-2\.amazonaws\.com/sentinel-s2-l2a-cogs/[a-zA-Z0-9_/.-]+/SCL\.tif',url):
        raise ValueError('Unexpected asset')
    if not 32641<=epsg<=32648:raise ValueError('Unexpected projection')
    x,y=Transformer.from_crs(4326,epsg,always_xy=True).transform(lon,lat)
    dx,rx,x0,ry,dy,y0=asset['proj:transform'][:6]
    if (dx,rx,ry,dy)!=(20,0,0,-20):raise ValueError('Changed raster grid')
    i,j=round((x-x0)/dx),round((y-y0)/dy)
    h,w=asset['proj:shape']
    if min(i,j,w-i,h-j)<100:return None
    with Image.open(io.BytesIO(read(url,18))) as raster:
        if raster.size!=(w,h) or max(w,h)>6000 or raster.mode not in ('L','P'):raise ValueError('Changed SCL encoding')
        extent=surface(raster,geometry,Transformer.from_crs(4326,epsg,always_xy=True).transform,x0,y0) if geometry else None
        patch=raster.crop((i-100,j-100,i+100,j+100)).tobytes()
    if len(patch)!=40000 or max(patch)>11:raise ValueError('Invalid classifications')
    count=sum(patch.count(k) for k in (4,5,6))
    if count==0:return None
    return dict(extent=extent,scene=feature['id'],observed=when.isoformat(timespec='seconds'),grid=base64.b64encode(patch).decode(),
                coverage=round(count/400,2),water=round(patch.count(6)*.0004,4) if count>=36000 else None,url=url)
def satellite(lat,lon,read=download,key=None):
    bounds=','.join(f'{v:.6f}' for v in [lon-.0002,lat-.0002,lon+.0002,lat+.0002])
    url=SEARCH+'?collections=sentinel-2-l2a&bbox='+bounds+'&limit=6'
    features=json.loads(read(url,2))['features']
    fallback=None
    for f in sorted(features,key=lambda f:f['properties']['datetime'], reverse=True)[:3]:
        try:s=window(f,lat,lon,read,boundary(key))
        except (ValueError,KeyError,TypeError,OSError):continue
        if not s:continue
        if s['water'] is not None:return s
        if not fallback:fallback=s
    if fallback:return fallback
    raise ValueError('No usable scene')
