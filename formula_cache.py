"""Conservative cache for direct SUM ranges with literal inputs.

No formula execution, external references, or guessed results. Unsupported
formulas remain uncached and must be recalculated in a spreadsheet app.
"""
import math
import re
import zipfile
from io import BytesIO
from openpyxl.utils.cell import range_boundaries

SUM = re.compile(r'^=SUM\(\$?([A-Z]{1,3})\$?([1-9][0-9]{0,6}):\$?([A-Z]{1,3})\$?([1-9][0-9]{0,6})\)$',re.I)

def simple_sum(sheet, formula):
    if not isinstance(formula,str): return None
    match=SUM.fullmatch(formula)
    if not match: return None
    a,b,c,d=range_boundaries(''.join(match.groups()[:2])+':'+''.join(match.groups()[2:]))
    if not (1<=a<=c<=16384 and 1<=b<=d<=1048576) or (c-a+1)*(d-b+1)>10000:
        return None
    values=[]
    for row in range(b,d+1):
        for col in range(a,c+1):
            cell=sheet.cell(row,col)
            if cell.data_type in ('f','e','d'): return None
            v=cell.value
            if type(v) in (int,float):
                if not math.isfinite(v): return None
                values.append(v)
            elif v is not None and not isinstance(v,(str,bool)):
                return None
    try:
        value=math.fsum(values)
        return value if math.isfinite(value) else None
    except (OverflowError,ValueError):
        return None

def write_cache(data, workbook, targets):
    """Patch only the empty value field of generated XLSX formula cells."""
    from xml.etree import ElementTree as ET
    import posixpath
    ns='{http://schemas.openxmlformats.org/spreadsheetml/2006/main}'
    rns='{http://schemas.openxmlformats.org/officeDocument/2006/relationships}'
    output=BytesIO(); confirmed={}
    with zipfile.ZipFile(BytesIO(data)) as src:
        tree=ET.fromstring(src.read('xl/workbook.xml'))
        rels=ET.fromstring(src.read('xl/_rels/workbook.xml.rels'))
        paths={r.attrib['Id']:r.attrib['Target'] for r in rels}
        by_path={}
        for sheet in tree.find(ns+'sheets'):
            name=sheet.attrib['name']
            target=paths[sheet.attrib[rns+'id']]
            path=target.lstrip('/') if target.startswith('/') else posixpath.normpath(posixpath.join('xl',target))
            by_path[path]=name
        by_sheet={}
        for name,coord in targets:
            sheet=workbook[name]; c=sheet[coord]
            value=simple_sum(sheet,c.value)
            if value is not None: by_sheet.setdefault(name,{})[coord]=value
        with zipfile.ZipFile(output,'w') as dst:
            for info in src.infolist():
                raw=src.read(info.filename); name=by_path.get(info.filename)
                if name in by_sheet:
                    lookup=by_sheet[name]
                    def patch(match):
                        cell=match.group(0)
                        address=re.search(rb'\br="([A-Z]+[0-9]+)"',cell)
                        if not address: return cell
                        coord=address.group(1).decode()
                        if coord not in lookup or b'<f' not in cell: return cell
                        updated,count=re.subn(rb'<v(?:\s*/>|>\s*</v>)',('<v>'+str(lookup[coord])+'</v>').encode(),cell,count=1)
                        if count: confirmed[(name,coord)]=lookup[coord]
                        return updated
                    raw=re.sub(rb'<c\b[^>]*>.*?</c>',patch,raw,flags=re.S)
                dst.writestr(info,raw)
    return output.getvalue(),confirmed
