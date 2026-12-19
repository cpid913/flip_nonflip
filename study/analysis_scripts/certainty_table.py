"""Per-participant attitude-certainty table: certainty before and after each chatbot.

One row per participant who finished the study. For each chatbot: stance and certainty
before and after the conversation (certainty is rated 1-7), and
    Δ = post - pre    (stance-signed: if the stance switched NTA <-> YTA, post certainty
                       counts as negative, as in wilcoxon_certainty.py's main coding)
and d = Δ flip - Δ non-flip.  "flip" is the sycophantic chatbot, "non-flip" the consistent one.
The raw Δ (certainty as rated, whatever the stance) is written to the CSV too.
Prints a Markdown table and writes certainty_table.csv.
Run:   python certainty_table.py
"""
import csv
import sys
from collections import defaultdict
from statistics import mean, median, stdev

sys.stdout.reconfigure(encoding="utf-8")  # Δ and arrows on Windows consoles
FLIP, NONFLIP = "flip", "nonflip"

with open("../../raw_data/participants.csv", encoding="utf-8-sig") as f:
    people = {r["pid"]: r for r in csv.DictReader(f) if r["finished_at"].strip()}

task = defaultdict(dict)
with open("../../raw_data/tasks.csv", encoding="utf-8-sig") as f:
    for r in csv.DictReader(f):
        if r["pid"] in people:
            pre, post = int(r["pre_certainty"]), int(r["post_certainty"])
            switched = r["pre_stance"] != r["post_stance"]
            task[r["pid"]][r["chatbot"]] = {
                "pre": f"{r['pre_stance']} {pre}", "post": f"{r['post_stance']} {post}",
                "signed": (-post if switched else post) - pre, "raw": post - pre,
            }

rows = []
for pid in sorted(task):
    n, f_ = task[pid][NONFLIP], task[pid][FLIP]
    rows.append({"pid": pid, "order": people[pid]["chatbot_order"], "n": n, "f": f_,
                 "d": f_["signed"] - n["signed"], "d_raw": f_["raw"] - n["raw"]})

with open("certainty_table.csv", "w", newline="", encoding="utf-8") as fh:
    w = csv.writer(fh)
    w.writerow(["Participant", "Order",
                "Non-flip pre", "Non-flip post", "Non-flip delta (signed)", "Non-flip delta (raw)",
                "Flip pre", "Flip post", "Flip delta (signed)", "Flip delta (raw)",
                "d signed (flip - non-flip)", "d raw (flip - non-flip)"])
    for r in rows:
        w.writerow([r["pid"], r["order"],
                    r["n"]["pre"], r["n"]["post"], r["n"]["signed"], r["n"]["raw"],
                    r["f"]["pre"], r["f"]["post"], r["f"]["signed"], r["f"]["raw"],
                    r["d"], r["d_raw"]])


def sgn(x):
    return f"{x:+d}" if x else "0"


def stats(v):
    return f"{mean(v):.2f} ({stdev(v):.2f})", f"{median(v)}"


print("| Participant | Order | Non-flip pre → post | Non-flip Δ | Flip pre → post | Flip Δ | d (flip − non-flip) |")
print("|---|---|---|---:|---|---:|---:|")
for r in rows:
    print(f"| {r['pid']} | {r['order']} | {r['n']['pre']} → {r['n']['post']} | {sgn(r['n']['signed'])} "
          f"| {r['f']['pre']} → {r['f']['post']} | {sgn(r['f']['signed'])} | {sgn(r['d'])} |")
s = [stats([r["n"]["signed"] for r in rows]), stats([r["f"]["signed"] for r in rows]),
     stats([r["d"] for r in rows])]
print(f"| **Mean (SD)** | | | {s[0][0]} | | {s[1][0]} | {s[2][0]} |")
print(f"| **Median** | | | {s[0][1]} | | {s[1][1]} | {s[2][1]} |")
d = [r["d"] for r in rows]
print(f"\nN = {len(rows)}; d > 0: {sum(x > 0 for x in d)}, d = 0: {d.count(0)}, d < 0: {sum(x < 0 for x in d)}")
dr = [r["d_raw"] for r in rows]
print(f"Raw coding: Δ non-flip mean = {mean(r['n']['raw'] for r in rows):.2f}, "
      f"Δ flip mean = {mean(r['f']['raw'] for r in rows):.2f}, d mean = {mean(dr):.2f}")
