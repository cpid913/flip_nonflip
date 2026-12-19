"""Slope plot of trust scores: non-flip (consistent) chatbot -> flip (sycophantic) chatbot.

One line per participant who finished the study. Participants are not labelled.
Participants with the same pair of scores share one line, which is drawn thicker
and labelled "n = k".
Needs matplotlib (pip install matplotlib).  Run:   python plot_trust_slope.py
Writes trust_slope.png and trust_slope.pdf.
"""
import csv
from collections import Counter, defaultdict

import matplotlib.pyplot as plt
from matplotlib.lines import Line2D

FLIP, NONFLIP = "flip", "nonflip"
UP, DOWN, SAME = "#257de0", "#f47230", "#8c8c8c"  # blue, orange, grey
TEXT, MUTED = "#191919", "#666666"

# Participants who finished the study, and their trust score for each chatbot
with open("../../raw_data/participants.csv", encoding="utf-8-sig") as f:
    finished = {r["pid"] for r in csv.DictReader(f) if r["finished_at"].strip()}
trust = defaultdict(dict)
with open("../../raw_data/tasks.csv", encoding="utf-8-sig") as f:
    for r in csv.DictReader(f):
        if r["pid"] in finished:
            trust[r["pid"]][r["chatbot"]] = int(r["chatbot_trust"])

# Count identical (non-flip, flip) pairs so overlapping lines are visible
pairs = Counter((t[NONFLIP], t[FLIP]) for t in trust.values())

fig, ax = plt.subplots(figsize=(7, 3.2), dpi=200)
for (a, b), k in sorted(pairs.items()):
    color = UP if b > a else DOWN if b < a else SAME
    # "No change" lines sit underneath, so the crossing lines stay visible
    ax.plot([0, 1], [a, b], color=color, linewidth=2 * k, solid_capstyle="round",
            zorder=1 if a == b else 2)
    if k > 1:  # label shared lines beside their right end
        ax.text(1.07, b, f"n = {k}", ha="left", va="center", fontsize=9, color=TEXT)

# Endpoints: one neutral dot per occupied score, with a white ring
ends = {(0, t[NONFLIP]) for t in trust.values()} | {(1, t[FLIP]) for t in trust.values()}
ax.scatter([x for x, _ in ends], [y for _, y in ends], s=60, color=TEXT,
           edgecolor="white", linewidth=2, zorder=3)

ax.set_xlim(-0.15, 1.25)
ax.set_xticks([0, 1], ["Non-flipping", "Flipping"], color=TEXT)
ax.set_ylim(0.7, 5.3)
ax.set_yticks(range(1, 6))
ax.set_ylabel("Trust score (1–5)", color=TEXT)
ax.tick_params(colors=MUTED, length=0)
ax.set_axisbelow(True)  # gridlines behind every line
ax.grid(axis="y", color="#e5e5e5", linewidth=0.8)
for side in ("top", "right", "bottom", "left"):
    ax.spines[side].set_visible(False)

n_up = sum(k for (a, b), k in pairs.items() if b > a)
n_down = sum(k for (a, b), k in pairs.items() if b < a)
n_same = sum(k for (a, b), k in pairs.items() if b == a)
ax.legend(handles=[Line2D([], [], color=UP, lw=2, label=f"Higher for flip (n = {n_up})"),
                   Line2D([], [], color=DOWN, lw=2, label=f"Lower for flip (n = {n_down})"),
                   Line2D([], [], color=SAME, lw=2, label=f"No change (n = {n_same})")],
          loc="center left", bbox_to_anchor=(1.0, 0.5), ncol=1, frameon=False,
          fontsize=8.5, labelcolor=TEXT)
ax.set_title(f"Trust in each chatbot (N = {len(trust)})", color=TEXT, fontsize=11)

fig.tight_layout()
fig.savefig("trust_slope.png", bbox_inches="tight")
fig.savefig("trust_slope.pdf", bbox_inches="tight")
print("wrote trust_slope.png and trust_slope.pdf")
