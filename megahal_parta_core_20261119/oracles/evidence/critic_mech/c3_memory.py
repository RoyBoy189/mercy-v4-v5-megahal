# "memory" design: random-index word vectors C_w, N_w; line vectors v, b, p; fit = cos(p(cue), b(reply)).
import json, re, math, random, hashlib, collections, sys
import numpy as np
R="c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/"
NTRAIN=int(sys.argv[1]) if len(sys.argv)>1 else 20000
tok=lambda s: re.findall(r"[a-z0-9']+", s.lower())
rows=[]
with open(R+"mercy_model_v4/experiments/ctp/pool/pool.jsonl",encoding="utf-8") as f:
    for l in f:
        d=json.loads(l); rows.append((d["dialogue_id"],d["context"],d["response"]))
# split by dialogue
ids=sorted(set(r[0] for r in rows)); random.Random(7).shuffle(ids)
test_ids=set(ids[:600]); 
test=[r for r in rows if r[0] in test_ids][:2000]
train=[r for r in rows if r[0] not in test_ids]; random.Random(8).shuffle(train); train=train[:NTRAIN]
D=1024
def rvec(w):
    h=hashlib.sha256(w.encode()).digest(); rng=random.Random(h)
    v=np.zeros(D,np.float32)
    for i in rng.sample(range(D),8): v[i]=rng.choice((-1,1))
    return v
vocab={}; 
def wid(w):
    if w not in vocab: vocab[w]=len(vocab)
    return vocab[w]
lines=[]
for _,c,r in train: lines.append(tok(c)); lines.append(tok(r))
df=collections.Counter(w for t in lines for w in set(t))
for t in lines:
    for w in t: wid(w)
V=len(vocab); Rm=np.zeros((V,D),np.float32)
for w,i in vocab.items(): Rm[i]=rvec(w)
NL=len(lines); g=np.zeros(V,np.float32)
for w,i in vocab.items(): g[i]=math.log(NL/df[w])
C=np.zeros((V,D),np.float32); N=np.zeros((V,D),np.float32)
for t in lines:
    ix=[vocab[w] for w in t]
    if not ix: continue
    s=Rm[ix].sum(0)
    for i in ix: C[i]+=s-Rm[i]
for k in range(0,len(lines),2):
    x=[vocab[w] for w in lines[k]]; y=[vocab[w] for w in lines[k+1]]
    if not x or not y: continue
    s=(g[y][:,None]*Rm[y]).sum(0)
    for i in set(x): N[i]+=s
def vec(t,M):
    ix=[vocab[w] for w in t if w in vocab]
    if not ix: return np.zeros(D,np.float32)
    v=(g[ix][:,None]*M[ix]).sum(0); n=np.linalg.norm(v); return v/n if n else v
tc=[tok(c) for _,c,_ in test]; tr=[tok(r) for _,_,r in test]
Vv=np.stack([vec(t,C) for t in tc]); Pp=np.stack([vec(t,N) for t in tc]); Bc=np.stack([vec(t,Rm) for t in tc]); Br=np.stack([vec(t,Rm) for t in tr])
def meanoff(M):
    S=M@M.T; n=len(M); return float((S.sum()-np.trace(S))/(n*n-n)), float(np.percentile(S[~np.eye(n,dtype=bool)],5))
print(f"train pairs {len(train)}, word types {V}, tokens {sum(len(t) for t in lines)}")
for nm,M in (("v (C_w, same-line)",Vv),("p (N_w, next-turn)",Pp),("b (index vectors, word match)",Bc)):
    m,p5=meanoff(M[:800]); print(f"  pairwise cosine between UNRELATED held-out lines, {nm}: mean {m:.3f}, 5th pct {p5:.3f}")
# leader clustering on v, threshold 0.5
cent=[]
for v in Vv:
    if not v.any(): continue
    if not cent or max(float(c@v) for c in cent)<0.5: cent.append(v)
print("  leader clusters over",len(Vv),"held-out lines at cosine 0.5:",len(cent))
# share of fit explained by the common direction
def auc(pos,neg):
    pos=np.asarray(pos); neg=np.asarray(neg); return float(((pos[:,None]>neg[None,:]).mean()+0.5*(pos[:,None]==neg[None,:]).mean()))
rng=np.random.default_rng(3); perm=rng.permutation(len(test))
def evalfit(P,B,label):
    true=(P*B).sum(1); shuf=(P*B[perm]).sum(1)
    # 1-of-20
    hit=0; n=len(P)
    for i in range(n):
        cand=[i]+list(rng.choice(n,19,replace=False)); sc=B[cand]@P[i]; hit+= int(np.argmax(sc)==0 and sc[0]>sc[1:].max())
    print(f"  {label}: AUROC true-vs-shuffled {auc(true[:1000],shuf[:1000]):.3f}; recall@1 of 20 {hit/n:.3f} (chance 0.05); mean fit true {true.mean():.3f} shuffled {shuf.mean():.3f}")
evalfit(Pp,Br,"fit = cos(p(cue), b(reply)) as designed")
mu=Pp.mean(0); Pc=Pp-mu; Pc/= (np.linalg.norm(Pc,axis=1,keepdims=True)+1e-9)
evalfit(Pc,Br,"fit with mean direction removed (not in design)")
evalfit(Bc,Br,"word overlap cos(b(cue), b(reply))")
# does fit just rank replies by typicality? correlation between fit to own cue and fit to the mean cue
typ=Br@(mu/np.linalg.norm(mu))
true=(Pp*Br).sum(1)
print("  corr( fit(cue_i, reply_i), cos(mean p, reply_i) ) =", round(float(np.corrcoef(true,typ)[0,1]),3))
# which reply wins most often across cues?
top=np.argmax(Pp[:500]@Br[:500].T,axis=1); cnt=collections.Counter(top.tolist()).most_common(3)
print("  among 500 held-out replies, the single reply ranked first for the most cues:", [(test[i][2][:60],c) for i,c in cnt])
