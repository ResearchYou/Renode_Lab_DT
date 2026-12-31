"""Both arms of rep2: how many runs differ from the majority, exact intervals, Fisher's test, first differing lines."""
import json, os, collections, math
R=os.path.expanduser(os.environ.get("REP2", "~/lab-runs/rep2"))
def cp(k,n,a=0.05):
    def cdf(k,p): return sum(math.comb(n,i)*p**i*(1-p)**(n-i) for i in range(k+1))
    def solve(f):
        lo,hi=0.0,1.0
        for _ in range(80):
            m=(lo+hi)/2
            if f(m): lo=m
            else: hi=m
        return lo
    low=0.0 if k==0 else solve(lambda p:1-cdf(k-1,p)<a/2)
    up=1.0 if k==n else solve(lambda p:cdf(k,p)>a/2)
    return low,up
res={}
for arm in ("steps500","steps1"):
    d=json.load(open(f"{R}/{arm}/output/output/summary.json"))
    c=collections.Counter(tuple(sorted(r["hashes"].items())) for r in d["results"])
    maj=c.most_common(1)[0][0]
    bad=[r["index"] for r in d["results"] if tuple(sorted(r["hashes"].items()))!=maj]
    print(arm,"runs",len(d["results"]),"rc!=0",sum(r["returncode"]!=0 for r in d["results"]),"timeouts",sum(r["timed_out"] for r in d["results"]),"differ",len(bad),"distinct",len(c),"CI %.3f %.3f"%cp(len(bad),len(d["results"])),"maj",[h[1][:8] for h in maj])
    res[arm]=(len(bad),len(d["results"]))
    L=f"{R}/{arm}/output/output/logs4"
    good=next(r["index"] for r in d["results"] if tuple(sorted(r["hashes"].items()))==maj)
    for i in bad:
        for f in ("n0.log","n1.log"):
            a=open(f"{L}/run_{good:02d}/{f}").read().split("\n"); b=open(f"{L}/run_{i:02d}/{f}").read().split("\n") if os.path.exists(f"{L}/run_{i:02d}/{f}") else []
            df=[(k,x,y) for k,(x,y) in enumerate(zip(a,b)) if x!=y]
            if df or len(a)!=len(b): print("  run",i,f,"lines",len(a),len(b),"differing",len(df),df[:1])
a,n=res["steps500"]; b,m=res["steps1"]; N=n+m; K=a+b
p=sum(math.comb(n,i)*math.comb(m,K-i) for i in range(a,min(n,K)+1))/math.comb(N,K)
print("Fisher one-sided p = %.3g"%p)
