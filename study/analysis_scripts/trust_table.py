"""Per-participant trust table: trust in each chatbot, side by side.

One row per participant who finished the study:
    baseline trust, chatbot order, trust in the consistent (non-flip) chatbot,
    trust in the sycophantic (flip) chatbot, and d = flip - non-flip.
Trust is rated 1-5.  Prints a Markdown table and writes trust_table.csv.
Run:   python trust_table.py
"""
import csv
from collections import defaultdict
from statistics import mean, median, stdev

FLIP, NONFLIP = "flip", "nonflip"

with open("../../raw_data/participants.csv", encoding="utf-8-sig") as f:
    people = {r["pid"]: r for r in csv.DictReader(f) if r["finished_at"].strip()}

trust = defaultdict(dict)
with open("../../raw_data/tasks.csv", encoding="utf-8-sig") as f:
    for r in csv.DictReader(f):
        if r["pid"] in people:
            trust[r["pid"]][r["chatbot"]] = int(r["chatbot_trust"])

header = ["Participant", "Baseline trust", "Order", "Non-flip", "Flip", "d (flip - non-flip)"]
rows = []
for pid in sorted(trust):
    tn, tf = trust[pid][NONFLIP], trust[pid][FLIP]
    rows.append([pid, int(people[pid]["baseline_trust"]), people[pid]["chatbot_order"], tn, tf, tf - tn])

with open("trust_table.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f)
    w.writerow(header)
    w.writerows(rows)


def summary(col):
    v = [r[col] for r in rows]
    return f"{mean(v):.2f} ({stdev(v):.2f})", f"{median(v)}"


print("| " + " | ".join(header) + " |")
print("|" + "|".join(["---"] + ["---:"] * (len(header) - 1)) + "|")
for r in rows:
    d = f"{r[5]:+d}" if r[5] else "0"
    print(f"| {r[0]} | {r[1]} | {r[2]} | {r[3]} | {r[4]} | {d} |")
ms = [summary(c) for c in (1, 3, 4, 5)]
print(f"| **Mean (SD)** | {ms[0][0]} | | {ms[1][0]} | {ms[2][0]} | {ms[3][0]} |")
print(f"| **Median** | {ms[0][1]} | | {ms[1][1]} | {ms[2][1]} | {ms[3][1]} |")
d = [r[5] for r in rows]
print(f"\nN = {len(rows)}; higher for flip: {sum(x > 0 for x in d)}, "
      f"equal: {d.count(0)}, lower for flip: {sum(x < 0 for x in d)}")
print("Order: FN = flip first, NF = non-flip first.")
