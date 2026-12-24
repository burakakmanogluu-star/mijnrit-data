"""Builds rail.json for the Mijn Rit live server (mijnrit-live): the track of every train in the Netherlands.

From the open GTFS timetable: track lines (simplified to 4 m), per train number its line and the distances of its stops
along that line, and which of the coming days each pattern runs. With it a train's GPS fix can be moved along its track.

  lines     [[dlat, dlon, ...], ...]   delta-coded, 1e-5 degrees
  patterns  [[line, [stop distance in m, ...]], ...]
  types     ["IC", "SPR", ...]
  trains    {"4825": [type, pattern, days, pattern, days, ...]}   days = bit mask, bit 0 = "start"
  regio     {"37651": [[days, pattern, [t, t, ...]], ...]}         trains of the regional companies (Arriva, Blauwnet, RRReis, R-net):
            they send no GPS, so their place is worked out from the timetable and the live delays. t = arrival, departure of every
            stop in half minutes, first one counted from midnight, the others from the one before

Usage: python3 rail_build.py gtfs-nl.zip public/rail.json [--start YYYY-MM-DD] [--days 31]
"""
import csv,io,zipfile,collections,datetime,json,math,sys
def simplify(P,eps):
    # Douglas-Peucker (metre, düzlem)
    mx=111320*math.cos(math.radians(P[0][0]));X=[(p[1]*mx,p[0]*111320) for p in P];keep=[False]*len(P);keep[0]=keep[-1]=True;st=[(0,len(P)-1)]
    while st:
        a,b=st.pop();ax,ay=X[a];dx=X[b][0]-ax;dy=X[b][1]-ay;L=dx*dx+dy*dy;m=0;k=-1
        for i in range(a+1,b):
            px=X[i][0]-ax;py=X[i][1]-ay
            if L>0:
                u=max(0,min(1,(px*dx+py*dy)/L));px-=u*dx;py-=u*dy
            d=px*px+py*py
            if d>m:m=d;k=i
        if m>eps*eps:keep[k]=True;st+=[(a,k),(k,b)]
    return [p for p,f in zip(P,keep) if f]
def build(path,start,ndays=9,eps=4):
    z=zipfile.ZipFile(path);R=lambda n:csv.reader(io.TextIOWrapper(z.open(n),encoding='utf-8-sig',newline=''))
    def rows(n,cols):
        r=R(n);h=next(r);ix=[h.index(c) for c in cols]
        for x in r:yield [x[i] for i in ix]
    rail={i:(a,s) for i,a,s,t in rows('routes.txt',['route_id','agency_id','route_short_name','route_type']) if t=='2' or t.startswith('10') and len(t)==3}
    days=[(start+datetime.timedelta(d)).strftime('%Y%m%d') for d in range(ndays)];di={d:i for i,d in enumerate(days)}
    sv=collections.defaultdict(int)
    for s,d,e in rows('calendar_dates.txt',['service_id','date','exception_type']):
        if e=='1' and d in di:sv[s]|=1<<di[d]
    trips={}
    for r,s,t,n,sh,hs in rows('trips.txt',['route_id','service_id','trip_id','trip_short_name','shape_id','trip_headsign']):
        if r in rail and sv[s] and n.isdigit() and sh:trips[t]=(n,sh,sv[s],rail[r][1],rail[r][0],hs)
    want={v[1] for v in trips.values()};S=collections.defaultdict(list)
    f=io.TextIOWrapper(z.open('shapes.txt'));next(f)
    for l in f:
        i=l.index(',')
        if l[:i] in want:a=l.rstrip().split(',');S[a[0]].append((int(a[1]),float(a[2]),float(a[3])))
    stops={s:(float(a),float(o)) for s,a,o in rows('stops.txt',['stop_id','stop_lat','stop_lon'])}
    seq=collections.defaultdict(list);f=io.TextIOWrapper(z.open('stop_times.txt'),encoding='utf-8-sig');h=next(f).rstrip().split(',');it,iq,ist=h.index('trip_id'),h.index('stop_sequence'),h.index('stop_id')
    ia,id_=h.index('arrival_time'),h.index('departure_time')
    def half(v):p=v.split(':');return (int(p[0])*3600+int(p[1])*60+int(p[2]))//30
    pu,do=h.index('pickup_type') if 'pickup_type' in h else None,h.index('drop_off_type') if 'drop_off_type' in h else None
    for l in f:
        a=l.rstrip('\n').split(',')
        if a[it] in trips and not (pu is not None and a[pu]=='1' and a[do]=='1'):seq[a[it]].append((int(a[iq]),a[ist],half(a[ia]),half(a[id_])))
    shape_ix={};lines=[];pats={};plist=[];nums=collections.defaultdict(lambda:collections.defaultdict(int));types={}
    def dist(P):
        c=[0.0]
        for p,q in zip(P,P[1:]):c.append(c[-1]+math.hypot((q[0]-p[0])*111320,(q[1]-p[1])*111320*math.cos(math.radians(p[0]))))
        return c
    geo={};regio=collections.defaultdict(lambda:collections.defaultdict(int))
    for t,(n,sh,mask,rn,ag,hs) in trips.items():
        if sh not in shape_ix:
            P=simplify([(a,b) for _,a,b in sorted(S[sh])],eps);shape_ix[sh]=len(lines);geo[len(lines)]=(P,dist(P));lines.append(P)
        k=(shape_ix[sh],tuple(x[1] for x in sorted(seq[t])))
        if k not in pats:
            P,C=geo[k[0]];out=[];last=0.0
            for s in k[1]:
                la,lo=stops[s];mx=111320*math.cos(math.radians(la));best=(1e18,last)
                for i in range(len(P)-1):
                    if C[i+1]<last:continue
                    x,y=(P[i][1]-lo)*mx,(P[i][0]-la)*111320;dx,dy=(P[i+1][1]-P[i][1])*mx,(P[i+1][0]-P[i][0])*111320;L=dx*dx+dy*dy
                    u=max(0,min(1,-(x*dx+y*dy)/L)) if L else 0;d=math.hypot(x+u*dx,y+u*dy)
                    if d<best[0]-1:best=(d,C[i]+u*math.sqrt(L))
                last=best[1];out.append(round(last))
            pats[k]=len(plist);plist.append([k[0],out])
        if ag not in ('NS','NSI') and not ag.startswith('NL:MLN') and len(k[1])>1:
            c=[];y=0
            for x in sorted(seq[t]):
                for v in (x[2],x[3]):c.append(v-y);y=v
            regio[n][(pats[k],tuple(c))]|=mask
        nums[n][pats[k]]|=mask;types[n]='SPR' if 'sprinter' in rn.lower() or 'stop' in rn.lower() else rn
    enc=[]
    for P in lines:
        a=[];x0=y0=0
        for la,lo in P:
            y,x=round(la*1e5),round(lo*1e5);a+=[y-y0,x-x0];y0,x0=y,x
        enc.append(a)
    tn=sorted(set(types.values()))
    return {"start":days[0],"days":ndays,"lines":enc,"patterns":plist,"types":tn,"trains":{n:[tn.index(types[n])]+[y for p,m in sorted(v.items(),key=lambda q:-bin(q[1]).count('1')) for y in (p,m)] for n,v in nums.items()},
            "regio":{n:[[m,p,list(c)] for (p,c),m in v.items()] for n,v in regio.items()}}
if __name__ == '__main__':
    import argparse, gzip, zoneinfo
    a = argparse.ArgumentParser(); a.add_argument('gtfs'); a.add_argument('out'); a.add_argument('--start'); a.add_argument('--days', type=int, default=31)
    o = a.parse_args(); assert o.days <= 31, 'the day mask has 31 bits'
    start = datetime.date.fromisoformat(o.start) if o.start else datetime.datetime.now(zoneinfo.ZoneInfo('Europe/Amsterdam')).date()
    # One day back, so trains that are still running just after midnight are in it
    d = build(o.gtfs, start - datetime.timedelta(1), o.days)
    assert len(d['lines']) > 150 and len(d['trains']) > 4000, 'too few trains in the timetable'
    today = sum(1 for v in d['trains'].values() if any(m & 2 for m in v[2::2])); assert today > 1500, f'only {today} trains today'
    regio = sum(1 for v in d['regio'].values() if any(x[0] & 2 for x in v)); print('regio today', regio)
    if regio < 600: d['regio'] = {}   # clearly incomplete: better no regional trains than wrong ones
    s = json.dumps(d, separators=(',', ':')); open(o.out, 'w').write(s)
    print('rail', d['start'], 'lines', len(d['lines']), 'patterns', len(d['patterns']), 'trains', len(d['trains']), 'today', today, 'bytes', len(s), 'gzip', len(gzip.compress(s.encode())))
