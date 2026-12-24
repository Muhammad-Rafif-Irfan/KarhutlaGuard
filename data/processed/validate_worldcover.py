from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
from PIL import Image
import json, re
root=Path(__file__).resolve().parents[1]
tiles=sorted((root/'raw/worldcover_2021_v200_tiles').glob('*.tif'))
assert len(tiles)==93, f'expected exactly 93 bbox-intersecting files, got {len(tiles)}'
Image.MAX_IMAGE_PIXELS=None
allowed={0,10,20,30,40,50,60,70,80,90,95,100}
items=[]; sample_classes=set()
for p in tiles:
 m=re.fullmatch(r'ESA_WorldCover_10m_2021_v200_([NS])(\d{2})([EW])(\d{3})_Map\.tif',p.name); assert m,p.name
 lat=(int(m.group(2)) * (1 if m.group(1)=='N' else -1)); lon=(int(m.group(4)) * (1 if m.group(3)=='E' else -1))
 assert -12<=lat<9 and 93<=lon<144, p.name
 with Image.open(p) as im:
  assert im.format=='TIFF' and im.size==(36000,36000) and im.mode=='P', (p.name,im.format,im.size,im.mode)
  tags=im.tag_v2
  assert tags.get(33550)==(8.333333333333333e-05,8.333333333333333e-05,0.0),p.name
  assert 4326 in tags.get(34735,()),p.name
  im.crop((0,0,128,128)).load()
  sample_classes.update(im.crop((0,0,128,128)).tobytes())
 items.append({'file':p.name,'bytes':p.stat().st_size,'sha256':sha256(p.read_bytes()).hexdigest(),'tile_west':lon,'tile_south':lat})
assert sample_classes and sample_classes <= allowed, sorted(sample_classes)
assert len(items)==93 and sum(x['bytes'] for x in items)==1_371_142_478
print('tiles',len(tiles),'bytes',sum(x['bytes'] for x in items),'sample_classes',sorted(sample_classes))
print('CRS EPSG:4326; tile dims 36000x36000; pixel size 0.00008333333333333333 degrees')
(root/'processed/worldcover_tile_inventory.json').write_text(json.dumps({'validated_at_utc':datetime.now(timezone.utc).isoformat(),'tile_count':len(tiles),'total_bytes':sum(x['bytes'] for x in items),'validation':'TIFF metadata, georeferencing, dimensions and 128x128 sample window checked per tile; not full-pixel QA','sampled_classes':sorted(sample_classes),'tiles':items},indent=2)+'\n')
