from pathlib import Path
from zipfile import ZipFile
from xml.etree import ElementTree as ET
import hashlib, json, struct
root=Path(__file__).resolve().parents[1]
arc=root/'raw/ind_simu_v01.zip'; dest=root/'geographic/ind_simu_v01'; dest.mkdir(exist_ok=True)
with ZipFile(arc) as z:
    for member in z.namelist():
        if member.startswith('SpatialReference/') or member in ('IND_SimU_v01_ReadMe.txt','AttributeData/AttributeData_ReadMe.txt'):
            z.extract(member,dest)
shp=dest/'SpatialReference/IND_SimU_v01.shp'
with shp.open('rb') as f:
    hdr=f.read(100)
    assert len(hdr)==100 and struct.unpack('>i',hdr[:4])[0]==9994
    shape_type=struct.unpack('<i',hdr[32:36])[0]
    bounds=struct.unpack('<4d',hdr[36:68])
# DBF header has record count at byte 4
with (dest/'SpatialReference/IND_SimU_v01.dbf').open('rb') as f:
    dbf=f.read(32); count=struct.unpack('<I',dbf[4:8])[0]
print('SimU polygon shapefile bytes',shp.stat().st_size,'shape_type',shape_type,'bounds',bounds,'features',count)
assert count>0 and bounds[0]>=94 and bounds[2]<=142 and bounds[1]>=-12 and bounds[3]<=7
xlsx=root/'raw/indonesia_peat_dataset_v01.xlsx'
with ZipFile(xlsx) as z:
    sheet=ET.fromstring(z.read('xl/worksheets/sheet1.xml'))
    ns={'m':'http://schemas.openxmlformats.org/spreadsheetml/2006/main'}
    main_rows=sheet.findall('.//m:sheetData/m:row',ns)
    main_cells=[c for row in main_rows[1:] for c in row.findall('m:c',ns)]
    blank_cells=sum(1 for c in main_cells if c.find('m:v',ns) is None and c.find('m:is',ns) is None)
    print('SimU_PeatType_Map serialized data cells',len(main_cells),'blank cells',blank_cells)
    wb=ET.fromstring(z.read('xl/workbook.xml'))
    print('peat workbook sheets',[e.attrib.get('name') for e in wb.findall('.//m:sheet',ns)])
    for name in [n for n in z.namelist() if n.startswith('xl/worksheets/sheet') and n.endswith('.xml')]:
        e=ET.fromstring(z.read(name)); rows=e.findall('.//m:sheetData/m:row',ns)
        print(name,'rows',len(rows))
manifest={'files':[]}
for p in [arc,xlsx,shp,dest/'SpatialReference/IND_SimU_v01.dbf',dest/'SpatialReference/IND_SimU_v01.prj']:
    manifest['files'].append({'path':str(p.relative_to(root)),'bytes':p.stat().st_size,'sha256':hashlib.sha256(p.read_bytes()).hexdigest()})
(root/'processed/peat_validation.json').write_text(json.dumps({'polygon_feature_count':count,'shape_type':shape_type,'bounds':bounds,'workbook_sheets':[e.attrib.get('name') for e in wb.findall('.//m:sheet',ns)],'files':manifest['files']},indent=2)+'\n')
