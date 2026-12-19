"""Wilcoxon signed-rank test: do participants trust the flip chatbot more than the non-flip one?

For each participant who finished the study:
    d = chatbot_trust (flip) - chatbot_trust (non-flip)        (trust is rated 1-5)
"flip" is the sycophantic chatbot (it switches to agree with the user);
"non-flip" is the consistent chatbot (it keeps its position).

One-sided test, H1: d is systematically above zero (more trust in the flip chatbot).
Zero differences are dropped (Wilcoxon's method). Exact p-value; no extra packages needed.
Run:   python wilcoxon_trust.py
"""
import csv
import math
from collections import defaultdict
from statistics import mean, median, stdev

FLIP, NONFLIP = "flip", "nonflip"

# 1. Participants who finished the study
with open("../../raw_data/participants.csv", encoding="utf-8-sig") as f:
    baseline = {r["pid"]: int(r["baseline_trust"]) for r in csv.DictReader(f) if r["finished_at"].strip()}
finished = set(baseline)

# 2. Trust score per participant and chatbot
trust = defaultdict(dict)
with open("../../raw_data/tasks.csv", encoding="utf-8-sig") as f:
    for r in csv.DictReader(f):
        if r["pid"] in finished:
            trust[r["pid"]][r["chatbot"]] = int(r["chatbot_trust"])

# 3. Paired difference d = trust_flip - trust_nonflip
print(f"{'pid':6}{'baseline':>9}{'flip':>6}{'non-flip':>10}{'d':>5}")
flip, nonflip, diffs = [], [], []
for pid in sorted(trust):
    tf, tn = trust[pid][FLIP], trust[pid][NONFLIP]
    flip.append(tf); nonflip.append(tn); diffs.append(tf - tn)
    print(f"{pid:6}{baseline[pid]:>9}{tf:>6}{tn:>10}{tf - tn:>5}")

print()
for name, v in [("baseline trust", list(baseline.values())), ("trust flip", flip), ("trust non-flip", nonflip), ("d", diffs)]:
    print(f"{name:15} mean = {mean(v):.2f}, SD = {stdev(v):.2f}, median = {median(v)}")
print(f"d > 0: {sum(d > 0 for d in diffs)}, d = 0: {diffs.count(0)}, d < 0: {sum(d < 0 for d in diffs)}")

# 4. Wilcoxon signed-rank: drop zero differences, rank |d| (average ranks for ties)
nonzero = [d for d in diffs if d != 0]
n = len(nonzero)
if n == 0:
    raise SystemExit("\nAll differences are zero: the test cannot be run.")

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

V = sum(r for r, d in zip(ranks, nonzero) if d > 0)  # sum of positive ranks (R's V, also W+)
w_minus = sum(r for r, d in zip(ranks, nonzero) if d < 0)

# 5. Exact one-sided p = P(V >= observed) under H0, every sign equally likely.
#    Ranks are multiples of 0.5, so count over doubled (integer) ranks.
counts = {0: 1}
for r in ranks:
    new = defaultdict(int)
    for s, c in counts.items():
        new[s] += c               # this rank gets a minus sign
        new[s + int(2 * r)] += c  # this rank gets a plus sign
    counts = new
p = sum(c for s, c in counts.items() if s >= round(2 * V)) / 2 ** n

# 6. Effect size r = Z / sqrt(N), Z from the normal approximation (tie-corrected)
ties = defaultdict(int)
for d in nonzero:
    ties[abs(d)] += 1
var = n * (n + 1) * (2 * n + 1) / 24 - sum(t ** 3 - t for t in ties.values()) / 48
z = (V - n * (n + 1) / 4) / math.sqrt(var) if var > 0 else float("nan")
rank_biserial = (V - w_minus) / (V + w_minus)

print()
print(f"N finished = {len(diffs)}, non-zero differences = {n} (zeros dropped)")
print(f"V = {V}, W- = {w_minus}")
print(f"exact one-sided p (flip > non-flip) = {p:.4f}")
print(f"Z = {z:.2f}, r = Z/sqrt(N) = {z / math.sqrt(len(diffs)):.2f} (N = {len(diffs)}), "
      f"{z / math.sqrt(n):.2f} (N = {n} non-zero)")
print(f"matched-pairs rank-biserial r = {rank_biserial:.2f}")
