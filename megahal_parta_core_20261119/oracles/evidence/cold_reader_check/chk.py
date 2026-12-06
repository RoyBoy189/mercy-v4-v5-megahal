import math
from collections import defaultdict
ex=[("do you like dogs","i love my dog"),("do you like cats","i love my cat"),("what is your name","my name is hal"),("do you like tea","i like green tea")]
# --- 3.4/3.5 voice = replies
c=[defaultdict(lambda: defaultdict(float)) for _ in range(3)]
for _,r in ex:
    s=["START"]+r.split()+["END"]
    for i in range(1,len(s)):
        for k in range(3):
            if k<=i: c[k][tuple(s[i-k:i])][s[i]]+=1
V=len(c[0][()])
def P(k,x,w):
    if k<0: return 1/(V+1)
    x=tuple(x)[-k:] if k>0 else ()
    lower=P(k-1,x[1:] if k>0 else (),w)
    if x in c[k]:
        n=sum(c[k][x].values()); q=len(c[k][x])
        return (c[k][x].get(w,0)+q*lower)/(n+q)
    return lower
print("V",V,"n0",sum(c[0][()].values()))
print("P0 dog",P(0,(),"dog"),"P1",P(1,("my",),"dog"),"P2",P(2,("love","my"),"dog"))
print("P2 name",P(2,("love","my"),"name"),"zebra",P(2,("love","my"),"zebra"))
print("sum",sum(P(2,("love","my"),w) for w in c[0][()])+P(2,("love","my"),"zebra"))
def G1(x1,w):
    d=c[1][(x1,)]; return d.get(w,0)/sum(d.values())
def G2(x2,x1,w,tau):
    x=(x2,x1)
    if x in c[2]:
        n=sum(c[2][x].values()); q=len(c[2][x])
        if n+tau*q==0: return float('nan')
        return (c[2][x].get(w,0)+tau*q*G1(x1,w))/(n+tau*q)
    return G1(x1,w)
for tau in (0,1):
    print(tau,[round(G2("love","my",w,tau),4) for w in ("dog","cat","name")])
seq=["START","i","love","my","name","is","hal","END"]
p=G1("START","i")
for i in range(2,len(seq)): p*=G2(seq[i-2],seq[i-1],seq[i],1)
print("walk prob from START",p)
# --- idf
def idf_over(lines):
    N=len(lines); df=defaultdict(int)
    for l in lines:
        for w in set(l.split()): df[w]+=1
    return lambda w: math.log((N+1)/(df[w]+1)), N
b="do you like birds".split()
for name,lines in (("all8",[x for p_ in ex for x in p_]),("cues",[p_[0] for p_ in ex]),("replies",[p_[1] for p_ in ex])):
    idf,N=idf_over(lines); print(name,N,[round(idf(w),3) for w in b])
# --- T
idf,N=idf_over([x for p_ in ex for x in p_])
T=defaultdict(lambda: defaultdict(float))
for cu,r in ex:
    cw=cu.split(); rw=r.split()
    for u in cw:
        for v in rw: T[u][v]+=1/(len(cw)*len(rw))
col=defaultdict(float)
for u in T:
    for v in T[u]: col[v]+=T[u][v]
tot=sum(col.values()); Vr=len(col)
print("total",tot,"Vr",Vr)
def P0(v,Vr=Vr): return (col.get(v,0)+1/Vr)/(tot+1)
def L(v,b,kappa,Vr=Vr):
    z=sum(idf(u) for u in b); s=0
    for u in b:
        row=sum(T[u].values()) if u in T else 0
        tv=T[u].get(v,0) if u in T else 0
        s+=idf(u)/z*((tv+kappa*P0(v,Vr))/(row+kappa))/P0(v,Vr)
    return s
def S(y,b,kappa,mu=0.3,mask=True,Vr=Vr):
    yw=[v for v in y.split() if not(mask and v in b)]
    if not yw: return 0
    return sum(math.log(1-mu+mu*L(v,b,kappa,Vr)) for v in yw)/len(yw)
for kappa in (1,2):
  for vr in (Vr,Vr+1):
    print("kappa",kappa,"Vr",vr,[round(L(v,b,kappa,vr),3) for v in ("love","dog","name","hal")],
      [round(S(y,b,kappa,Vr=vr),3) for y in ("i love my dog","i like green tea","i love my name is hal","my name is hal")],
      "unmasked tea",round(S("i like green tea",b,kappa,mask=False,Vr=vr),3))
