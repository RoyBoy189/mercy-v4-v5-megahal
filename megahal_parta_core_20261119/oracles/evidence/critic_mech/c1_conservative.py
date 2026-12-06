# Tiny hand corpus for the "conservative" design: TRIG, P_T, blend, score S.
import math, collections
pairs = [("do you like dogs","i love my dog"),("do you like cats","i love my cat"),("what is your name","my name is hal")]
lines = [l for p in pairs for l in p]
tok = lambda s: s.split()
N_lines = len(lines)
DF = collections.Counter(w for l in lines for w in set(tok(l)))
TRIG = collections.defaultdict(lambda: collections.defaultdict(float))
for a,b in pairs:
    A,B = tok(a),tok(b)
    for u in A:
        for v in B: TRIG[u][v] += 1/(len(A)*len(B))
# voice counts (all SEED), orders 0..2 with START/END
c = [collections.defaultdict(lambda: collections.defaultdict(float)) for _ in range(3)]
for l in lines:
    w = ["<s>"]+tok(l)+["</s>"]
    for i in range(1,len(w)):
        for k in range(3):
            if i-k < 0: continue
            c[k][tuple(w[i-k:i])][w[i]] += 1
vocab = sorted(set(w for l in lines for w in tok(l))|{"</s>"})
V = len(vocab)
def P0(s):
    d=c[0][()]; n=sum(d.values()); q=len(d); return (d.get(s,0)+q/(V+1))/(n+q)
def P1raw(s,x):
    d=c[1].get((x,));
    return d.get(s,0)/sum(d.values()) if d else None
def P1(s,x):
    d=c[1].get((x,))
    if not d: return P0(s)
    n=sum(d.values()); q=len(d); return (d.get(s,0)+q*P0(s))/(n+q)
def P2(s,x,full=True):
    d=c[2].get(tuple(x))
    low = P1(s,x[-1]) if full else P1raw(s,x[-1])
    if not d: return ("UNDEF 0/0" if not full else low)
    n=sum(d.values()); q=len(d); return (d.get(s,0)+q*low)/(n+q)
def PT(h):
    wts={}
    for u in tok(h): wts[u]=math.log((N_lines+1)/(DF.get(u,0)+1))
    Z=sum(wts.values()); out=collections.defaultdict(float); lost=0
    for u,a in wts.items():
        row=TRIG.get(u)
        if not row: lost+=a/Z; continue
        t=sum(row.values())
        for v,x in row.items(): out[v]+=a/Z*x/t
    return out,lost,{u:round(a/Z,3) for u,a in wts.items()}
for h in ["do you like dogs","do you like zebras","i love my dog"]:
    pt,lost,w=PT(h)
    print("h =",h); print("  word weights",w); print("  P_T",{k:round(v,3) for k,v in sorted(pt.items(),key=lambda kv:-kv[1])}); print("  sum P_T",round(sum(pt.values()),3),"mass with undefined row (0/0)",round(lost,3))
print("row TRIG[dogs] normalised:",{k:v/sum(TRIG['dogs'].values()) for k,v in TRIG['dogs'].items()}, "(one exposure)")
mu=0.3
def S(r,h):
    pt,_,_=PT(h); w=["<s>"]+tok(r)+["</s>"]; tot=0; det=[]
    for i in range(1,len(w)):
        x=w[max(0,i-2):i]
        p2=P2(w[i],x) if len(x)==2 else P1(w[i],x[-1])
        t=pt.get(w[i],0)
        term=math.log((1-mu)*p2+mu*t)-math.log(p2); tot+=term; det.append((w[i],round(p2,3),round(t,3),round(term,3)))
    return tot/(len(w)-1),det
h="do you like dogs"
for r in ["i love my dog","i love my name is hal","my dog","i love my cat","dog"]:
    s,det=S(r,h); print(f"S({r!r}|{h!r}) = {s:.3f}", det)
# sampling weight ratio P_T/P_0
pt,_,_=PT(h)
print("boost 1+P_T/P_0:",{v:round(1+pt[v]/P0(v),2) for v in pt})
print("sum_s P2(s|('love','my')) full blend:",round(sum(P2(s,('love','my')) for s in vocab),4), " unseen ctx ('dog','name') generation form:",P2('is',('dog','name'),full=False))
