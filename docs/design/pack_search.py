# Design search that chose the section 5 constants of docs/SCENARIO.md (2026-12-14).
# Grid over charge current, F1/F2/F3 severity, ride load and thermal constants; scores the
# section 5 targets with "none" and "table" BMU policies. Run: python3 pack_search.py 6
# (cluster, ~15 s on 6 CPUs). Kept as the record of how the targets were derived; the
# trusted model is trusted/common/pack_model.c and pack_ref.py.
import json, itertools, sys, multiprocessing as mp
TAB=[(0,3.0),(.05,3.3),(.1,3.45),(.2,3.55),(.3,3.62),(.4,3.67),(.5,3.72),(.6,3.80),(.7,3.88),(.8,3.97),(.9,4.07),(.95,4.13),(1.0,4.2)]
def ocv(s):
    if s<=0: return 3.0+s*6.0
    if s>=1: return 4.2
    for (a,va),(b,vb) in zip(TAB,TAB[1:]):
        if s<=b: return va+(vb-va)*(s-a)/(b-a)
REGEN=(19.5,25.5,30.5)
def demand(t,P):
    if t<3: return 0
    if t<13: return -P['ich']
    if t<16: return 0
    for a in REGEN:
        if a<=t<a+1: return -20
    if P['h0']<=t<P['h0']+6: return P['hill']
    if t>=17 and ((t-17)%4)<1 and t<40: return P['acc']
    if t<40: return P['base']
    return 0
def run(P,policy):
    cap=[20.0]*16; r0=[0.002]*16; soc=[0.72]*16
    cap[5]=P['cap6']; r0[5]=0.002*P['rf6']; soc[5]=round(1-(0.28*20/P['cap6']),2); soc[12]=0.72+P['off13']
    v1=[0.0]*16; dtp=0.6; chg=P['ich']; dis=60.0; latched=P['ich']
    T=[25.0]*4; rth=[P['rth']]*4; rth[2]*=P['f3']; cth=P['cth']
    o={'c13_415':None,'c13_420':None,'c13_max':0,'c6_min':9,'c6_300':None,'c6_280':None,'soc':{},'c6_max':0,'Tmax':[0]*4,'T3_50':None}
    v=[ocv(s) for s in soc]
    for k in range(4000):
        t=k*0.01
        if policy=='table' and k%10==0:
            vmax=max(v); vmin=min(v); tm=max(T)
            c=P['ich'] if vmax<4.15 else 6 if vmax<4.18 else 2 if vmax<4.20 else 0
            latched=min(latched,c); chg=latched
            if vmin>=3.10: dis=60
            elif vmin>=3.00: dis=20+(vmin-3.0)/0.1*40
            elif vmin>=2.90: dis=(vmin-2.9)/0.1*20
            else: dis=0
            if tm>=60: dis=0
            elif tm>=50: dis=dis*(60-tm)/10
        I=max(-chg,min(dis,demand(t,P)))
        for i in range(16):
            soc[i]-=I*dtp/(cap[i]*3600)
            v1[i]+=(I*0.0015-v1[i])*dtp/20
            v[i]=ocv(soc[i])-I*r0[i]-v1[i]
        for m in range(4):
            heat=sum(I*I*r0[i] for i in range(4*m,4*m+4))
            T[m]+=(heat-(T[m]-25)/rth[m])/cth*dtp
            o['Tmax'][m]=max(o['Tmax'][m],round(T[m],2))
        t2=round(t+0.01,2)
        if o['T3_50'] is None and T[2]>=50: o['T3_50']=t2
        if o['c13_415'] is None and v[12]>=4.15: o['c13_415']=t2
        if o['c13_420'] is None and v[12]>=4.20: o['c13_420']=t2
        o['c13_max']=max(o['c13_max'],round(v[12],4)); o['c6_max']=max(o['c6_max'],round(v[5],4))
        if t2>16:
            o['c6_min']=min(o['c6_min'],round(v[5],4))
            if o['c6_300'] is None and v[5]<3.0: o['c6_300']=t2
            if o['c6_280'] is None and v[5]<2.8: o['c6_280']=t2
        if t2 in (3.0,13.0,16.0,40.0): o['soc'][t2]=round(sum(soc)/16,3); o['soc6_%g'%t2]=round(soc[5],3)
    return o
def score(P):
    n=run(P,'none'); tb=run(P,'table'); bad=[]
    h0=P['h0']
    if not (n['c13_415'] and 7.5<=n['c13_415']<=10): bad.append('415')
    if not (n['c13_420'] and 10<=n['c13_420']<13): bad.append('420')
    if not (4.145<=tb['c13_max']<4.20): bad.append('taper')
    if not (n['c6_300'] and h0+2<=n['c6_300']<=h0+5.5): bad.append('c6_300')
    if not (n['c6_280'] and n['c6_280']<h0+6): bad.append('c6_280')
    if not (tb['c6_min']>2.85): bad.append('c6_table')
    if not (tb['soc6_40']>0.0): bad.append('soc6_neg')
    if not (0.78<=tb['soc'][13.0]<=0.90): bad.append('soc13')
    if not (0.30<=tb['soc'][40.0]<=0.55): bad.append('soc40')
    if n['c6_max']>=4.10: bad.append('c6_top')
    if not (38<=n['Tmax'][0]<=46): bad.append('Tnorm')
    if not (n['Tmax'][2]>=60): bad.append('T3_none')
    if not (n['T3_50'] and h0<=n['T3_50']<h0+6): bad.append('T3_50')
    if not (tb['Tmax'][2]<60): bad.append('T3_table')
    return {'P':P,'bad':bad,'none':n,'table':tb}
if __name__=='__main__':
    grid=dict(ich=[12],off13=[0.16],cap6=[10,10.5,11],rf6=[1.6,2.0],base=[4,5,6],acc=[20],hill=[45,50],h0=[33],rth=[0.8,1.0,1.2],cth=[100,150,200],f3=[2,2.5,3])
    keys=list(grid); combos=[dict(zip(keys,c)) for c in itertools.product(*grid.values())]
    with mp.Pool(int(sys.argv[1])) as pool: res=pool.map(score,combos,chunksize=8)
    res.sort(key=lambda r:len(r['bad']))
    print('combos',len(res),'perfect',sum(1 for r in res if not r['bad']))
    from collections import Counter
    print('fail counts',Counter(b for r in res for b in r['bad']))
    for r in res[:10]: print(json.dumps(r))
