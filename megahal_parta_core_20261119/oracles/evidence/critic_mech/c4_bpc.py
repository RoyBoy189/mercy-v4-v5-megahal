# Is "bits/char under VOICE minus bits/char under HEARD" a voice receipt, or a training-size receipt?
import sys, json, random
R="c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/"
sys.path.insert(0,R+"mercy_model_v5/experiments/identity_prior_20261101")
from letter_prior import LetterPrior
pers=[l.strip() for l in open(R+"megahal_study_20261115/fixtures/personality_default.txt",encoding="utf-8") if l.strip()]
random.Random(5).shuffle(pers)
pool=[]
with open(R+"mercy_model_v4/experiments/ctp/pool/pool.jsonl",encoding="utf-8") as f:
    for i,l in enumerate(f):
        if i>=80000: break
        pool.append(json.loads(l)["response"])
random.Random(6).shuffle(pool)
voice=LetterPrior("voice"); 
for l in pers[:299]: voice.update(l)
own_held=pers[299:]; other_held=pool[-200:]
def mean_bpc(m,ls):
    b=c=0
    for l in ls:
        r=m.bits(l); b+=r["bits"]; c+=r["chars"]
    return b/c
print(f"VOICE = 299 personality lines ({voice.chars} chars). Held-out: 50 personality lines (own), 200 pool lines (other).")
print(f"  own lines under VOICE: {mean_bpc(voice,own_held):.3f} bpc; other lines under VOICE: {mean_bpc(voice,other_held):.3f} bpc")
# in-sample effect: score an own line after it was learned
v2=LetterPrior("v2")
for l in pers[:299]: v2.update(l)
before=mean_bpc(v2,own_held)
for l in own_held: v2.update(l)
print(f"  own held-out lines scored BEFORE own-line update {before:.3f} bpc, AFTER (in-sample) {mean_bpc(v2,own_held):.3f} bpc")
heard=LetterPrior("heard"); done=0
for n in (300,3000,30000):
    for l in pool[done:n]: heard.update(l)
    done=n
    wins=sum(voice.bits(l)["bits"]<heard.bits(l)["bits"] for l in own_held)
    print(f"  HEARD = {n} pool lines ({heard.chars} chars): own lines under HEARD {mean_bpc(heard,own_held):.3f} bpc; own lines closer to VOICE on {wins}/{len(own_held)}; other lines under HEARD {mean_bpc(heard,other_held):.3f}")
