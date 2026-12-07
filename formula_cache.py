"""Conservative numeric cache for SUM and binary cell arithmetic."""
import math
import re
import zipfile
from advanced_formulas import evaluate
from io import BytesIO
from openpyxl.utils.cell import range_boundaries

SUM = re.compile(r'^=SUM\(\$?([A-Z]{1,3})\$?([1-9][0-9]{0,6}):\$?([A-Z]{1,3})\$?([1-9][0-9]{0,6})\)$',re.I)
REF = r'\$?[A-Z]{1,3}\$?[1-9][0-9]{0,6}'
BINARY = re.compile(r'^=\s*('+REF+r')\s*([+\-*/])\s*('+REF+r')\s*$',re.I)

class Evaluator:
    def __init__(self,sheet):
        self.sheet=sheet
        self.memo={}
        self.visiting=set()
        self.budget=200000

    def cell(self,coord,depth=0):
        coord=coord.replace('$','').upper()
        if coord in self.memo: return self.memo[coord]
        if coord in self.visiting or depth>64 or self.budget<=0: return None
        self.budget-=1
        try:
            a,b,c,d=range_boundaries(coord)
            if not (1<=a<=16384 and 1<=b<=1048576): return None
            cell=self.sheet.cell(b,a)
            v=cell.value
            if cell.data_type=='f':
                self.visiting.add(coord)
                try: value=self.formula(v,depth+1)
                finally: self.visiting.remove(coord)
            elif cell.data_type in ('e','d'): value=None
            elif type(v) in (int,float): value=float(v)
            elif v is None: value=0.0
            elif isinstance(v,bool): value=float(v)
            else: value=None
            if value is not None and not math.isfinite(value): value=None
            self.memo[coord]=value
            return value
        except (ValueError,TypeError,OverflowError,ZeroDivisionError):
            return None

    def formula(self,formula,depth):
        if not isinstance(formula,str): return None
        match=SUM.fullmatch(formula)
        if match:
            a,b,c,d=range_boundaries(''.join(match.groups()[:2])+':'+''.join(match.groups()[2:]))
            if not (1<=a<=c<=16384 and 1<=b<=d<=1048576) or (c-a+1)*(d-b+1)>10000: return None
            values=[]
            for row in range(b,d+1):
                for col in range(a,c+1):
                    if self.budget<=0: return None
                    self.budget-=1
                    cell=self.sheet.cell(row,col)
                    if cell.data_type!='f' and (cell.value is None or isinstance(cell.value,(str,bool))) and cell.data_type!='e': continue
                    value=self.cell(cell.coordinate,depth)
                    if value is None: return None
                    values.append(value)
            return math.fsum(values)
        match=BINARY.fullmatch(formula)
        if match:
            a,op,b=match.groups()
            left,right=self.cell(a,depth),self.cell(b,depth)
            if left is None or right is None: return None
            if op=='+': return left+right
            if op=='-': return left-right
            if op=='*': return left*right
            if op=='/' and right!=0: return left/right
        return evaluate(self,formula,depth)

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
        evaluators={}
        for name,coord in targets:
            sheet=workbook[name]; c=sheet[coord]
            if c.data_type!='f': continue
            if name not in evaluators: evaluators[name]=Evaluator(sheet)
            value=evaluators[name].cell(coord)
            if value is not None: by_sheet.setdefault(name,{})[coord]=value
        with zipfile.ZipFile(output,'w') as dst:
            for info in src.infolist():
                raw=src.read(info.filename); name=by_path.get(info.filename)
                if name in by_sheet:
                    lookup=by_sheet[name]
                    def patch(match):
                        cell=match.group(0)
                        address=re.search(rb'\br="([A-Z]+[0-9]+)"',cell)
                        if not address or cell.endswith(b'/>'): return cell
                        coord=address.group(1).decode()
                        if coord not in lookup or b'<f' not in cell: return cell
                        updated,count=re.subn(rb'<v(?:\s*/>|>\s*</v>)',('<v>'+str(lookup[coord])+'</v>').encode(),cell,count=1)
                        if count: confirmed[(name,coord)]=lookup[coord]
                        return updated
                    raw=re.sub(rb'<c\b[^>]*?/>|<c\b[^>]*?(?<!/)>.*?</c>',patch,raw,flags=re.S)
                dst.writestr(info,raw)
    return output.getvalue(),confirmed
