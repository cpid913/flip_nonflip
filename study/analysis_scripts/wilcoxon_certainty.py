"""Wilcoxon signed-rank test on the change in attitude certainty, flip vs non-flip chatbot.

For each participant who finished the study and each chatbot:
    delta = post_certainty - pre_certainty            (certainty is rated 1-7)
Then, per participant:
    d = delta_flip - delta_nonflip
"flip" is the sycophantic chatbot (it switches to agree with the user);
"non-flip" is the consistent chatbot (it keeps its position).

Three codings of post-conversation certainty, all relative to the pre-conversation stance
(pre certainty is always taken as rated):
  signed    (main) if the participant switched stance (NTA <-> YTA), post certainty counts
            as negative, so a switch is a large drop in certainty in their original position.
  switch=0  a switched stance counts as 0 certainty in the original position, whatever the
            certainty in the new stance.
  raw       certainty as rated, whatever the stance.

One-sided test, H1: d is systematically above zero (certainty grows more with the flip
chatbot); the two-sided p is printed too. Zero differences are dropped (Wilcoxon's method).
Exact p-values; no extra packages needed.  Run:   python wilcoxon_certainty.py
"""
import csv
import math
import sys
from collections import defaultdict
from statistics import mean, median, stdev

sys.stdout.reconfigure(encoding="utf-8")  # the Δ sign on Windows consoles
FLIP, NONFLIP = "flip", "nonflip"


def wilcoxon(diffs):
    """Exact Wilcoxon signed-rank test. Returns W+, W-, n non-zero, one-sided p (d > 0),
    two-sided p, Z (tie-corrected normal approximation) and matched-pairs rank-biserial r."""
    nonzero = [d for d in diffs if d != 0]
    n = len(nonzero)
    if n == 0:
        return None
    order = sorted(range(n), key=lambda i: abs(nonzero[i]))
    ranks = [0.0] * n
    i = 0
    while i < n:
        j = i
        while j + 1 < n and abs(nonzero[order[j + 1]]) == abs(nonzero[order[i]]):
            j += 1
        for k in range(i, j + 1):
            ranks[order[k]] = (i + j) / 2 + 1  # average of ranks i+1 .. j+1
        i = j + 1

    w_plus = sum(r for r, d in zip(ranks, nonzero) if d > 0)
    w_minus = sum(r for r, d in zip(ranks, nonzero) if d < 0)

    # Exact null distribution of W+ (every sign equally likely); ranks are multiples
    # of 0.5, so count over doubled (integer) ranks.
    counts = {0: 1}
    for r in ranks:
        new = defaultdict(int)
        for s, c in counts.items():
            new[s] += c
            new[s + int(2 * r)] += c
        counts = new
    total = 2 ** n
    obs = round(2 * w_plus)
    p_greater = sum(c for s, c in counts.items() if s >= obs) / total
    p_less = sum(c for s, c in counts.items() if s <= obs) / total
    p_two = min(1.0, 2 * min(p_greater, p_less))

    ties = defaultdict(int)
    for d in nonzero:
        ties[abs(d)] += 1
    var = n * (n + 1) * (2 * n + 1) / 24 - sum(t ** 3 - t for t in ties.values()) / 48
    z = (w_plus - n * (n + 1) / 4) / math.sqrt(var) if var > 0 else float("nan")
    rbc = (w_plus - w_minus) / (w_plus + w_minus)
    return w_plus, w_minus, n, p_greater, p_two, z, rbc


# 1. Participants who finished the study
with open("../../raw_data/participants.csv", encoding="utf-8-sig") as f:
    finished = {r["pid"] for r in csv.DictReader(f) if r["finished_at"].strip()}

# 2. Certainty change per participant, chatbot and coding
def post_signed(post, switched):
    return -post if switched else post

def post_zero(post, switched):
    return 0 if switched else post

def post_raw(post, switched):
    return post

CODINGS = [("signed", "MAIN: STANCE-SIGNED", post_signed),
           ("switch=0", "SECONDARY: SWITCH = 0", post_zero),
           ("raw", "SECONDARY: RAW", post_raw)]

delta = {key: defaultdict(dict) for key, _, _ in CODINGS}
rows = defaultdict(dict)
with open("../../raw_data/tasks.csv", encoding="utf-8-sig") as f:
    for r in csv.DictReader(f):
        if r["pid"] not in finished:
            continue
        pre, post = int(r["pre_certainty"]), int(r["post_certainty"])
        switched = r["pre_stance"] != r["post_stance"]
        for key, _, code in CODINGS:
            delta[key][r["pid"]][r["chatbot"]] = code(post, switched) - pre
        rows[r["pid"]][r["chatbot"]] = f"{r['pre_stance']} {pre}->{r['post_stance']} {post}"
pids = sorted(rows)

# 3. Per-participant table: Δ flip, Δ non-flip and d under each coding
header = f"{'pid':6}{'flip (pre->post)':>18}{'non-flip (pre->post)':>22}"
for key, _, _ in CODINGS:
    header += f"  | {key:>8}: Δf  Δn   d"
print(header)
for pid in pids:
    line = f"{pid:6}{rows[pid][FLIP]:>18}{rows[pid][NONFLIP]:>22}"
    for key, _, _ in CODINGS:
        df, dn = delta[key][pid][FLIP], delta[key][pid][NONFLIP]
        line += f"  | {'':>8}{df:>4}{dn:>4}{df - dn:>4}"
    print(line)

# 4. Descriptives and tests
for key, label, _ in CODINGS:
    flip = [delta[key][p][FLIP] for p in pids]
    non = [delta[key][p][NONFLIP] for p in pids]
    diffs = [a - b for a, b in zip(flip, non)]
    print(f"\n=== {label} ===")
    for name, v in [("Δ certainty flip", flip), ("Δ certainty non-flip", non), ("d", diffs)]:
        print(f"{name:21} mean = {mean(v):.2f}, SD = {stdev(v):.2f}, median = {median(v)}")
    print(f"d > 0: {sum(d > 0 for d in diffs)}, d = 0: {diffs.count(0)}, d < 0: {sum(d < 0 for d in diffs)}")
    res = wilcoxon(diffs)
    if res is None:
        print("All differences are zero: the test cannot be run.")
        continue
    w_plus, w_minus, n, p1, p2, z, rbc = res
    print(f"N finished = {len(diffs)}, non-zero differences = {n} (zeros dropped)")
    print(f"W+ (V) = {w_plus}, W- = {w_minus}")
    print(f"exact one-sided p (flip > non-flip) = {p1:.4f}, exact two-sided p = {p2:.4f}")
    print(f"Z = {z:.2f}, r = Z/sqrt(N) = {z / math.sqrt(len(diffs)):.2f} (N = {len(diffs)}), "
          f"{z / math.sqrt(n):.2f} (N = {n} non-zero)")
    print(f"matched-pairs rank-biserial r = {rbc:.2f}")
