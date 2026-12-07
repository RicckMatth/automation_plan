"""Compare executable configurations without relying on generated node IDs."""
import json
from collections import Counter
import flow

def entries(graph):
    by,inc,out,order,start,end=flow.validate(graph)
    rows=[]
    for k in order:
        n=by[k]
        if n['type'] in ('trigger','review'):continue
        cfg=n.get('config',{})
        if n['type']=='operation':
            rows.extend({'type':'operation','config':op} for op in cfg.get('operations',[]))
        else:rows.append({'type':n['type'],'config':cfg})
    return rows

def compare(current,proposed):
    before,after=entries(current),entries(proposed)
    def encode(x):return json.dumps(x,sort_keys=True,ensure_ascii=False,separators=(',',':'))
    a,b=[encode(x) for x in before],[encode(x) for x in after]
    ca,cb=Counter(a),Counter(b)
    return {'before_name':current.get('name','Fluxo'),'after_name':proposed.get('name','Fluxo'),
            'before_count':len(a),'after_count':len(b),'unchanged':sum((ca&cb).values()),
            'removed':[json.loads(x) for x in (ca-cb).elements()],
            'added':[json.loads(x) for x in (cb-ca).elements()],
            'sequence_changed':a!=b}
