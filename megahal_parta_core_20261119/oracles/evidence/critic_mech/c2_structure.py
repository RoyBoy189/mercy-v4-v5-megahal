# "structure" design: boundary rule, slots, fill formula, on the 349-line personality and pool samples (word level, case-folded).
import math, re, json, random, collections, sys
R="c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/"
tok=lambda s: re.findall(r"[a-z0-9']+|[^\sa-z0-9']", s.lower())
pers=[l.strip() for l in open(R+"megahal_study_20261115/fixtures/personality_default.txt",encoding="utf-8") if l.strip()]
pool=[]
with open(R+"mercy_model_v4/experiments/ctp/pool/pool.jsonl",encoding="utf-8") as f:
    for i,l in enumerate(f):
        if i>=60000: break
        pool.append(json.loads(l)["response"])
random.Random(1).shuffle(pool)
def ent(d):
    n=sum(d.values()); return -sum(c/n*math.log2(c/n) for c in d.values())
def cuts(lines, train):
    f=collections.defaultdict(collections.Counter); b=collections.defaultdict(collections.Counter)
    for l in train:
        t=["<s>","<s>"]+tok(l)+["</s>","</s>"]
        for i in range(2,len(t)):
            f[(t[i-2],t[i-1])][t[i]]+=1
        for i in range(len(t)-2):
            b[(t[i+1],t[i+2])][t[i]]+=1
    out=[]
    for l in lines:
        t=["<s>","<s>"]+tok(l)+["</s>","</s>"]
        Hf=lambda i: ent(f[(t[i-1],t[i])]) if 1<=i<len(t) and (t[i-1],t[i]) in f else 0.0
        Hb=lambda i: ent(b[(t[i],t[i+1])]) if i+1<len(t) and (t[i],t[i+1]) in b else 0.0
        c=[]
        for i in range(2,len(t)-3):   # gap between t[i], t[i+1], both real tokens
            c.append(Hf(i)>Hf(i-1) or Hb(i+1)>Hb(i+2))
        out.append(c)
    return out
def report(name, lines, hold=50):
    a=cuts(lines[:-hold], lines[:-hold]); bfull=cuts(lines[:-hold], lines)
    g=sum(len(c) for c in a); k=sum(sum(c) for c in a)
    flips=sum(x!=y for c1,c2 in zip(a,bfull) for x,y in zip(c1,c2))
    lens=[]; 
    for c in a:
        run=1
        for x in c:
            if x: lens.append(run); run=1
            else: run+=1
        lens.append(run)
    lineflip=sum(c1!=c2 for c1,c2 in zip(a,bfull))
    print(f"{name}: lines {len(lines)-hold}, gaps {g}, cut share {k/g:.3f}, mean unit len {sum(lens)/len(lens):.2f} tokens, single-token units {sum(l==1 for l in lens)/len(lens):.3f}, units = whole line {sum(len(c)>0 and not any(c) for c in a)/len(a):.3f}")
    print(f"   after adding {hold} more lines ({hold/(len(lines)-hold):.1%} more data): gaps whose cut status flips {flips}/{g} = {flips/g:.4f}; old lines re-segmented {lineflip}/{len(a)} = {lineflip/len(a):.3f}")
report("personality", pers, 50)
report("pool 1,000", pool[:1050], 50)
report("pool 10,000", pool[:10100], 100)
# slots
def slots(lines, name):
    tri=collections.Counter(); 
    T=[["<s>"]+tok(l)+["</s>"] for l in lines]
    for t in T:
        for i in range(1,len(t)-1): tri[(t[i-1],t[i],t[i+1])]+=1
    F=collections.defaultdict(set); ctxs=collections.defaultdict(set); big=set()
    for (a,x,b) in tri: F[(a,b)].add(x); ctxs[x].add((a,b))
    for t in T:
        for i in range(len(t)-1): big.add((t[i],t[i+1]))
    n=s=adj=0; pairs=[]
    for t in T:
        is_slot=[False]+[len(F[(t[i-1],t[i+1])])>=2 for i in range(1,len(t)-1)]+[False]
        for i in range(1,len(t)-1):
            n+=1
            if is_slot[i]:
                s+=1
                if is_slot[i-1] or is_slot[i+1]: adj+=1
                if is_slot[i+1] and i+1<len(t)-1: pairs.append((t[i-1],t[i],t[i+1],t[i+2]))
    # independent fills of two adjacent slots (each using the ORIGINAL neighbour, as the design's P(x|a,b,t) does)
    rng=random.Random(2); un=tot=0
    for (a,x,y,b) in pairs:
        fx=[z for z in F[(a,y)] if z!=x]; fy=[z for z in F[(x,b)] if z!=y]
        if fx and fy:
            tot+=1; un+= (rng.choice(fx),rng.choice(fy)) not in big
    # similarity term: sh(x,t)=#shared two-sided contexts, 0 if under 2. Is sum_z sh(z,t) zero?
    inv=collections.defaultdict(set)
    for x,cs in ctxs.items():
        for c in cs: inv[c].add(x)
    zero=0; types=list(ctxs)
    for t_ in types:
        cnt=collections.Counter()
        for c in ctxs[t_]:
            for z in inv[c]:
                if z!=t_: cnt[z]+=1
        if not any(v>=2 for v in cnt.values()): zero+=1
    print(f"{name}: tokens {n}, slot share {s/n:.3f}, slots with an adjacent slot {adj/max(s,1):.3f}; adjacent-slot pairs filled independently -> unattested bigram {un}/{tot} = {un/max(tot,1):.3f}; word types where sum_z sh(z,t)=0 (similarity term 0/0) {zero}/{len(types)} = {zero/len(types):.3f}")
slots(pers,"personality"); slots(pool[:1000],"pool 1,000"); slots(pool[:10000],"pool 10,000")
# nPMI of a once-seen pair of once-seen frames
for N in (1000,100000):
    p=1/N; print("nPMI singleton pair, N =",N, math.log(p/(p*p))/-math.log(p))
