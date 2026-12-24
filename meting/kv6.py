import zmq,gzip,re,time,collections,json,sys
c=zmq.Context(); s=c.socket(zmq.SUB); s.connect('tcp://pubsub.besteffort.ndovloket.nl:7658')
OPS="GVB RIG CXX QBUZZ IVU KEOLIS ARR EBS".split()
for o in OPS: s.setsockopt_string(zmq.SUBSCRIBE,f'/{o}/KV6posinfo')
s.RCVTIMEO=20000
end=time.time()+float(sys.argv[1]); st=collections.Counter(); xy=collections.Counter(); lag=collections.defaultdict(list); ex={}; ev=open('ev.jsonl','w')
tag=lambda x,k:(re.search('<'+k+r'>([^<]*)<',x) or [None,None])[1]
from datetime import datetime,timezone,timedelta
while time.time()<end:
    try: m=s.recv_multipart()
    except zmq.Again: print('stil'); continue
    now=time.time(); x=gzip.decompress(m[1]).decode('utf-8','replace'); topic=m[0].decode().split('/')[1]
    ns=re.search(r'<([\w-]+):dataownercode>',x)
    if ns: x=x.replace(ns[1]+':','')
    p=x.split('<dataownercode>')
    for i in range(1,len(p)):
        kind=re.split(r'[\s>]',p[i-1][p[i-1].rfind('<')+1:])[0]; op=p[i][:p[i].index('<')]; q=p[i]
        X=tag(q,'rd-x'); ok=bool(X and X.lstrip('-').isdigit() and int(X)>0)
        st[(topic,op,kind)]+=1; xy[(topic,op,kind)]+=ok
        t=tag(q,'timestamp')
        try:
            d=datetime.fromisoformat(t.replace('Z','+00:00')); d=d if d.tzinfo else d.replace(tzinfo=timezone(timedelta(hours=1))); lag[(topic,op,kind)].append(now-d.timestamp())
        except Exception: d=None
        if (op,kind) not in ex: ex[(op,kind)]=q[:900]
        ev.write(json.dumps([round(now,1),round(d.timestamp()) if d else None,op,kind,tag(q,'lineplanningnumber'),tag(q,'journeynumber'),tag(q,'vehiclenumber'),tag(q,'userstopcode'),tag(q,'passagesequencenumber'),X,tag(q,'rd-y'),tag(q,'punctuality'),tag(q,'distancesincelastuserstop')])+'\n')
for k,n in sorted(st.items()):
    l=sorted(lag[k]) or [0]; print(k,n,'konumlu',xy[k],'gecikme',round(l[len(l)//2]),round(l[len(l)*9//10]))
for k in ex:
    if k[0]=='ARR': print('---',k,ex[k])
