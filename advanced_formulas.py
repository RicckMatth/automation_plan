"""Restricted numeric Excel functions. Unsupported syntax returns pending."""
import math,re
from openpyxl.utils.cell import range_boundaries
REF=r'\$?[A-Z]{1,3}\$?[1-9][0-9]{0,6}'
NUM=r'[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[Ee][+-]?\d+)?%?'
ARG=REF+'|'+NUM

def split_args(s):
    # No nested calls or escaped double quotes in this restricted grammar.
    parts=re.findall(r'"[^"]*"|[^,"]+',s)
    if ','.join(parts)!=s: raise ValueError('Sintaxe não suportada.')
    return [p.strip() for p in parts]

def scalar(ev,s,depth):
    if re.fullmatch(NUM,s):
        return float(s[:-1])/100 if s.endswith('%') else float(s)
    if re.fullmatch(REF,s,re.I): return ev.cell(s,depth)
    return None

def literal(ev,s,depth):
    if re.fullmatch(r'"[^"]*"',s): return s[1:-1]
    if re.fullmatch(REF,s,re.I):
        c=ev.sheet[s.replace('$','').upper()]
        if c.data_type=='f': return ev.cell(s,depth)
        if c.data_type in ('e','d'): raise ValueError('Valor não suportado.')
        return c.value
    v=scalar(ev,s,depth)
    if v is None: raise ValueError('Argumento não suportado.')
    return v

def area(ev,s,depth):
    if not re.fullmatch(REF+'(?::'+REF+')?',s,re.I): raise ValueError('Intervalo inválido.')
    a,b,c,d=range_boundaries(s.replace('$','').upper())
    if not (1<=a<=c<=16384 and 1<=b<=d<=1048576) or (c-a+1)*(d-b+1)>10000: raise ValueError('Intervalo excedido.')
    values=[]
    for r in range(b,d+1):
        line=[]
        for k in range(a,c+1):
            ev.budget-=1
            if ev.budget<=0: raise ValueError('Limite de cálculo.')
            cell=ev.sheet.cell(r,k)
            if cell.data_type=='f':
                value=ev.cell(cell.coordinate,depth)
                if value is None: raise ValueError('Dependência pendente.')
            elif cell.data_type in ('e','d'): raise ValueError('Dependência não suportada.')
            else: value=cell.value
            line.append(value)
        values.append(line)
    return values

def flat(a): return [x for r in a for x in r]
def number(x): return type(x) in (int,float) and math.isfinite(x)
def compare(a,b,op):
    if number(a) and number(b): pass
    elif isinstance(a,str) and isinstance(b,str): a,b=a.casefold(),b.casefold()
    else:
        if op in ('=','<>'): return op=='<>'
        raise ValueError('Comparação de tipos diferentes.')
    if op=='=': return a==b
    if op=='<>': return a!=b
    if op=='>': return a>b
    if op=='<': return a<b
    if op=='>=': return a>=b
    if op=='<=': return a<=b
    raise ValueError('Comparador inválido.')

def criteria(ev,s,depth):
    v=literal(ev,s,depth)
    op='='
    if isinstance(v,str):
        if any(c in v for c in '*?~'): raise ValueError('Curingas não suportados.')
        m=re.match(r'^(>=|<=|<>|=|>|<)(.*)$',v)
        if m: op,v=m.groups()
        if re.fullmatch(NUM,v): v=scalar(ev,v,depth)
        if v=='': raise ValueError('Critério vazio não suportado.')
    if v is None or isinstance(v,bool): raise ValueError('Critério não suportado.')
    def match(x):
        if x is None or isinstance(x,bool): raise ValueError('Critério sobre vazio ou booleano pendente.')
        if number(v) and isinstance(x,str): raise ValueError('Critério numérico em texto pendente.')
        return compare(x,v,op)
    return match

def evaluate(ev,formula,depth):
    if depth>64 or ev.budget<=0 or len(formula)>8192: return None
    # Same-sheet numeric references, constants and a single binary operator.
    m=re.fullmatch(r'=\s*('+ARG+r')\s*([+\-*/])\s*('+ARG+r')\s*',formula,re.I)
    if m:
        a,op,b=m.groups(); x,y=scalar(ev,a,depth),scalar(ev,b,depth)
        if x is None or y is None: return None
        return {'+':lambda:x+y,'-':lambda:x-y,'*':lambda:x*y,'/':lambda:x/y}[op]()
    m=re.fullmatch(r'=\s*('+ARG+r')\s*',formula,re.I)
    if m: return scalar(ev,m[1],depth)
    m=re.fullmatch(r'=(?:_xlfn\.)?([A-Z.]+)\((.*)\)',formula,re.I)
    if not m: return None
    fn=m[1].upper(); args=split_args(m[2])
    if fn in ('AVERAGE','MIN','MAX','COUNT') and len(args)==1:
        values=[v for v in flat(area(ev,args[0],depth)) if number(v)]
        if fn=='COUNT': return len(values)
        if not values: return None
        return {'AVERAGE':lambda:math.fsum(values)/len(values),'MIN':lambda:min(values),'MAX':lambda:max(values)}[fn]()
    if fn=='IF' and len(args)==3:
        cond=re.fullmatch(r'('+ARG+r')\s*(>=|<=|<>|=|>|<)\s*('+ARG+r')',args[0],re.I)
        if not cond: return None
        a,op,b=cond.groups(); x,y=scalar(ev,a,depth),scalar(ev,b,depth)
        if x is None or y is None: return None
        return scalar(ev,args[1] if compare(x,y,op) else args[2],depth)
    if fn in ('COUNTIF','SUMIF','SUMIFS'):
        if fn=='COUNTIF' and len(args)==2:
            vals=flat(area(ev,args[0],depth)); match=criteria(ev,args[1],depth)
            return sum(match(v) for v in vals)
        if fn=='SUMIF' and len(args)==3:
            ranges=[(area(ev,args[0],depth),criteria(ev,args[1],depth))]; sums=area(ev,args[2],depth)
        elif fn=='SUMIFS' and len(args)>=3 and len(args)%2==1:
            sums=area(ev,args[0],depth);ranges=[(area(ev,args[i],depth),criteria(ev,args[i+1],depth)) for i in range(1,len(args),2)]
        else: return None
        if any(len(a)!=len(sums) or len(a[0])!=len(sums[0]) for a,_ in ranges): return None
        result=[]
        for i,row in enumerate(sums):
            for j,v in enumerate(row):
                if all(test(a[i][j]) for a,test in ranges):
                    if v is None or isinstance(v,(str,bool)): continue
                    if not number(v): return None
                    result.append(v)
        return math.fsum(result)
    if fn=='VLOOKUP' and len(args)==4 and args[3].upper() in ('FALSE','0'):
        key=literal(ev,args[0],depth); rows=area(ev,args[1],depth)
        idx=scalar(ev,args[2],depth)
        if idx is None or int(idx)!=idx or not 1<=idx<=len(rows[0]): return None
        for row in rows:
            if compare(row[0],key,'='):
                v=row[int(idx)-1]
                return v if number(v) else None
        return None
    if fn=='XLOOKUP' and len(args)==3:
        key=literal(ev,args[0],depth); a=area(ev,args[1],depth); b=area(ev,args[2],depth)
        if len(a)!=len(b) or len(a[0])!=len(b[0]) or (len(a)>1 and len(a[0])>1): return None
        for k,v in zip(flat(a),flat(b)):
            if compare(k,key,'='): return v if number(v) else None
    return None
