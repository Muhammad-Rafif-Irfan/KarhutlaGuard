from pathlib import Path
import hashlib, json
from zipfile import ZipFile
root=Path(__file__).resolve().parents[1]
m=json.loads((root/'manifest.json').read_text())
for d in m['datasets']:
    if d.get('path') and d['path'].endswith(('.geojson','.json','.xlsx','.zip')) and ';' not in d['path']:
        for part in d['path'].split('; '):
            path=root/part
            if path.is_file(): assert path.stat().st_size>0, part
inv=json.loads((root/'processed/worldcover_tile_inventory.json').read_text())
assert len(inv['tiles'])==93 and sum(t['bytes'] for t in inv['tiles'])==inv['total_bytes']
for t in inv['tiles']:
    p=root/'raw/worldcover_2021_v200_tiles'/t['file']
    assert p.is_file() and p.stat().st_size==t['bytes'], t['file']
    assert hashlib.sha256(p.read_bytes()).hexdigest()==t['sha256'], t['file']
assert len(m['datasets'])==9
with ZipFile(root/'raw/ind_simu_v01.zip') as z: assert z.testzip() is None
with ZipFile(root/'raw/indonesia_peat_dataset_v01.xlsx') as z: assert z.testzip() is None
print('manifest datasets',len(m['datasets']))
print('WorldCover inventory: 93 files, all present, byte sizes and SHA256 verified; total bytes',inv['total_bytes'])
print('Zenodo ZIP/XLSX containers: CRC integrity passed')
