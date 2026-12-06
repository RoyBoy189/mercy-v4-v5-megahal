import math
from collections import defaultdict
base=[("do you like dogs","i love my dog"),("do you like cats","i love my cat"),("what is your name","my name is hal"),("do you like tea","i like green tea")]
def run(ex,b,cands,kappa=1,mu=0.3):
    lines=[x for p in ex for x in p]; N=len(lines); df=defaultdict(int)
    for l in lines:
        for w in set(l.split()): df[w]+=1
    idf=lambda w: math.log((N+1)/(df[w]+1))
    T=defaultdict(lambda: defaultdict(float)); col=defaultdict(float)
    for cu,r in ex:
        cw=cu.split(); rw=r.split()
        for u in cw:
            for v in rw: T[u][v]+=1/(len(cw)*len(rw)); col[v]+=1/(len(cw)*len(rw))
    tot=sum(col.values()); Vr=len(col)
    P0=lambda v:(col.get(v,0)+1/Vr)/(tot+1)
    b=b.split(); z=sum(idf(u) for u in b)
    def L(v):
        s=0
        for u in b:
            row=sum(T[u].values()) if u in T else 0; tv=T[u].get(v,0) if u in T else 0
            s+=idf(u)/z*((tv+kappa*P0(v))/(row+kappa))/P0(v)
        return s
    def S(y):
        yw=[v for v in y.split() if v not in b]
        return sum(math.log(1-mu+mu*L(v)) for v in yw)/len(yw) if yw else 0
    print("N",N,"Vr",Vr,"tot",tot,"idf",{u:round(idf(u),3) for u in b})
    print(" L",{v:round(L(v),3) for v in ("dog","cat","love","my","i")})
    print(" seedw",{v:round(max(L(v)-1,0),3) for v in ("i","love","my","dog","cat","name","is","hal","like","green","tea")})
    for y in cands: print("  S(%s) = %+.3f"%(y,S(y)))
c=["i love my dog","i love my cat","i like green tea","my name is hal"]
run(base,"do you like birds",c)
run(base+[("do you like birds","my cat likes birds")],"do you like birds",c)
