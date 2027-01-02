import glob,os,re,json
H=os.path.expanduser('~/lab-runs/')
def summ(d):
    o=[]; sights=set()
    for g in range(3):
        p=f'{d}/gateway-{g}.log'
        if not os.path.exists(p): return None
        t=open(p,errors='replace').read(); s=re.findall(r'GHOST_SUMMARY.*?valid=(\d+) rotations=(\d+) rogues=(\d+) replays=(\d+)',t)
        o.append(tuple(map(int,s[-1])) if s else None)
        sights|=set(re.findall(r'GHOST_SIGHT gateway=\d+ tag=\d+ sector=\d+ epoch=\d+',t))
    return o,sights
old={}
for d in glob.glob(H+'gt28mx/l3-first/output/batch/reference@s[01]/output')+glob.glob(H+'gt28s/l3/output/batch/reference@s*/output'):
    s=int(re.search(r'reference@s(\d+)/',d)[1]); old[s]=d
new={int(re.search(r'/s(\d+)$',d)[1]):d for d in glob.glob(H+'gtq3/output/output/gtq/s*')}
new[0]=H+'gtq2/output/output/gtq/w100'
for s in sorted(new):
    n=summ(new[s]); c=json.load(open(new[s]+'/renode-run.json'))['cpu_seconds']
    v='pass' if 'SURVIVED' in open(new[s]+'/log.txt',errors='replace').read() else 'NOT'
    line=f's{s} {v} {c:.0f}s new {n[0]} sights {len(n[1])}'
    if s in old:
        o=summ(old[s]); co=json.load(open(old[s]+'/renode-run.json'))['cpu_seconds']; line+=f' | old {co:.0f}s {o[0]} sights {len(o[1])} lost {sorted(o[1]-n[1])} gained {sorted(n[1]-o[1])}'
    print(line)
