import json,sys
def cargar(p):
    t=open(p).read()
    if t.lstrip().startswith('['):
        t=json.loads(t)[0]['text']
    i=t.find('{');return json.loads(t[i:])
def walk(o,clave):
    if isinstance(o,dict):
        if clave in o: yield o
        for v in o.values(): yield from walk(v,clave)
    elif isinstance(o,list):
        for v in o: yield from walk(v,clave)
