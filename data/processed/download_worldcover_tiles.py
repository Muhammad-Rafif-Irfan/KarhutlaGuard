from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
import requests

root=Path(__file__).resolve().parents[1]
dest=root/'raw/worldcover_2021_v200_tiles'; dest.mkdir(exist_ok=True)
base='https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/map/'
names=[]
for south in range(-12,9,3):
  for west in range(93,144,3):
    lat=f'S{abs(south):02d}' if south<0 else f'N{south:02d}'
    lon=f'W{abs(west):03d}' if west<0 else f'E{west:03d}'
    name=f'ESA_WorldCover_10m_2021_v200_{lat}{lon}_Map.tif'
    try:
      r=requests.head(base+name,timeout=20)
      if r.status_code==200: names.append((name,int(r.headers.get('Content-Length','0'))))
    except requests.RequestException: pass

def get(item):
  name,size=item; path=dest/name
  if path.exists() and path.stat().st_size==size: return name,size,'cached'
  last=None
  for attempt in range(4):
    try:
      with requests.get(base+name,stream=True,timeout=(45,120)) as r:
        r.raise_for_status()
        tmp=path.with_suffix('.part')
        with tmp.open('wb') as f:
          for chunk in r.iter_content(1024*1024):
            if chunk:f.write(chunk)
        if tmp.stat().st_size!=size: raise RuntimeError(f'{name}: expected {size}, got {tmp.stat().st_size}')
        tmp.replace(path)
      return name,size,'downloaded'
    except Exception as e:
      last=e
  raise last
completed=[]
with ThreadPoolExecutor(max_workers=2) as pool:
  futures=[pool.submit(get,x) for x in names]
  for f in as_completed(futures): completed.append(f.result())
print('tiles',len(completed),'bytes',sum(x[1] for x in completed),'downloaded',sum(x[2]=='downloaded' for x in completed))
