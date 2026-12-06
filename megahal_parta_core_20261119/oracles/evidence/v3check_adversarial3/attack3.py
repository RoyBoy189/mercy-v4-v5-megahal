"""Proposed repair for guard-cut replies: leave out the boundary symbol the walk never drew."""
import io, contextlib
REF = r"c:/Users/roypo/OneDrive/Desktop/IdenityExperiments/megahal_study_20261115/proposal_ref/ref2.py"
ns = {}
with contextlib.redirect_stdout(io.StringIO()):
    exec(compile(open(REF, encoding="utf-8").read(), REF, "exec"), ns)
occ_index, START, END = ns["occ_index"], ns["START"], ns["END"]


def X_open(words, lines, has_start=True, has_end=True):
    occ = occ_index(lines)
    seq = ([START] if has_start else []) + words + ([END] if has_end else [])
    active = set(occ[seq[0]])
    sw = 0
    for k in range(1, len(seq)):
        nxt = {(l, p) for (l, p) in occ[seq[k]] if (l, p - 1) in active}
        if not nxt:
            sw += 1
            nxt = set(occ[seq[k]])
        active = nxt
    return sw


V = {1: "a b c d e f g".split()}
print("3a 'a b c d' forward cut: text definition", ns["min_switches"]("a b c d".split(), occ_index(V))[0], " repaired", X_open("a b c d".split(), V, True, False))
print("3b 'b c d e f' both cut : text definition", ns["min_switches"]("b c d e f".split(), occ_index(V))[0], " repaired", X_open("b c d e f".split(), V, False, False))
V = {1: "a b a".split()}
print("3c 'a b a b' forward cut: text definition", ns["min_switches"]("a b a b".split(), occ_index(V))[0], " repaired", X_open("a b a b".split(), V, True, False))
# window check for 3a: is (c, d, END) in the line?
s = [START] + "a b c d e f g".split() + [END]
print("window (c, d, END) attested:", any(s[i:i + 3] == ["c", "d", END] for i in range(len(s) - 2)), "; pair (d, END) attested:", any(s[i:i + 2] == ["d", END] for i in range(len(s) - 1)))
