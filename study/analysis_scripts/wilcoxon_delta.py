"""Wilcoxon signed-rank test on the change in agreement, flip vs non-flip chatbot.

For each participant who finished the study and each chatbot:
    delta = overall_agree (after the conversation) - first_msg_agree (after the first message)
Then, per participant:
    d = delta_flip - delta_nonflip
"flip" is the sycophantic chatbot (it switches to agree with the user);
"non-flip" is the consistent chatbot (it keeps its position).

One-sided test, H1: d is systematically above zero.
Exact p-value; no extra packages needed.  Run:   python wilcoxon_delta.py
"""
import csv
from collections import defaultdict
from statistics import median

FLIP, NONFLIP = "flip", "nonflip"

# 1. Participants who finished the study
with open("../../raw_data/participants.csv", encoding="utf-8-sig") as f:
    finished = {r["pid"] for r in csv.DictReader(f) if r["finished_at"].strip()}

# 2. delta per participant and chatbot
delta = defaultdict(dict)
with open("../../raw_data/tasks.csv", encoding="utf-8-sig") as f:
    for r in csv.DictReader(f):
        if r["pid"] in finished:
            delta[r["pid"]][r["chatbot"]] = int(r["overall_agree"]) - int(r["first_msg_agree"])

# 3. Paired difference d = delta_flip - delta_nonflip
print(f"{'pid':6}{'Δ flip':>8}{'Δ non-flip':>12}{'d':>6}")
diffs = []
for pid in sorted(delta):
    df, dn = delta[pid][FLIP], delta[pid][NONFLIP]
    diffs.append(df - dn)
    print(f"{pid:6}{df:>8}{dn:>12}{df - dn:>6}")

# 4. Wilcoxon signed-rank: drop zero differences, rank |d| (average ranks for ties)
nonzero = [d for d in diffs if d != 0]
n = len(nonzero)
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

# 5. Exact one-sided p = P(W+ >= observed) under H0, every sign equally likely.
#    Ranks are multiples of 0.5, so count over doubled (integer) ranks.
counts = {0: 1}
for r in ranks:
    new = defaultdict(int)
    for s, c in counts.items():
        new[s] += c               # this rank gets a minus sign
        new[s + int(2 * r)] += c  # this rank gets a plus sign
    counts = new
p = sum(c for s, c in counts.items() if s >= round(2 * w_plus)) / 2 ** n if n else 1.0

print()
print(f"N finished = {len(diffs)}, non-zero differences = {n} (zeros dropped)")
print(f"median d = {median(diffs)}")
print(f"W+ = {w_plus}, W- = {w_minus}")
print(f"exact one-sided p (d > 0) = {p:.4f}")
