"""Slope plots of attitude certainty, before -> after the conversation, one panel per chatbot.

Certainty (1-7) is signed relative to the stance given before the conversation:
if the participant switched stance (NTA <-> YTA), the post certainty is plotted as
negative. Points above the zero line hold the original stance; points below it hold
the opposite stance.

One line per participant who finished the study. Participants are not labelled.
Participants with the same (pre, post) pair share one line, drawn thicker and
labelled "n = k".
Needs matplotlib (pip install matplotlib).  Run:   python plot_certainty_slope.py
Writes certainty_slope.png and certainty_slope.pdf.
"""
import csv
from collections import Counter

import matplotlib.pyplot as plt
from matplotlib.lines import Line2D

FLIP, NONFLIP = "flip", "nonflip"
PANELS = [(FLIP, "Flipping"), (NONFLIP, "Non-flipping")]
UP, DOWN, SAME = "#257de0", "#f47230", "#8c8c8c"  # blue, orange, grey (as in trust_slope)
TEXT, MUTED, GRID = "#191919", "#666666", "#e5e5e5"

# Participants who finished the study, and their (pre, signed post) certainty per chatbot
with open("../../raw_data/participants.csv", encoding="utf-8-sig") as f:
    finished = {r["pid"] for r in csv.DictReader(f) if r["finished_at"].strip()}
pairs = {FLIP: Counter(), NONFLIP: Counter()}
with open("../../raw_data/tasks.csv", encoding="utf-8-sig") as f:
    for r in csv.DictReader(f):
        if r["pid"] in finished:
            pre, post = int(r["pre_certainty"]), int(r["post_certainty"])
            if r["pre_stance"] != r["post_stance"]:
                post = -post
            pairs[r["chatbot"]][(pre, post)] += 1
n_total = sum(pairs[FLIP].values())

fig, axes = plt.subplots(1, 2, figsize=(8, 4.6), dpi=200, sharey=True)
for ax, (bot, title) in zip(axes, PANELS):
    for (a, b), k in sorted(pairs[bot].items()):
        color = UP if b > a else DOWN if b < a else SAME
        # "No change" lines sit underneath, so the changing lines stay visible
        ax.plot([0, 1], [a, b], color=color, linewidth=2 * k, solid_capstyle="round",
                zorder=1 if a == b else 2)
        if k > 1:  # label shared lines beside their right end
            ax.text(1.07, b, f"n = {k}", ha="left", va="center", fontsize=8.5, color=TEXT)

    # Endpoints: one neutral dot per occupied value, with a white ring
    ends = {(0, a) for a, _ in pairs[bot]} | {(1, b) for _, b in pairs[bot]}
    ax.scatter([x for x, _ in ends], [y for _, y in ends], s=50, color=TEXT,
               edgecolor="white", linewidth=2, zorder=3)

    # Zero line: the boundary between the original and the opposite stance
    ax.axhline(0, color=MUTED, linewidth=1, zorder=0)

    ax.set_xlim(-0.15, 1.3)
    ax.set_xticks([0, 1], ["Before", "After"], color=TEXT)
    ax.set_title(title, color=TEXT, fontsize=10.5)
    ax.tick_params(colors=MUTED, length=0)
    ax.set_axisbelow(True)
    ax.grid(axis="y", color=GRID, linewidth=0.8)
    for side in ("top", "right", "bottom", "left"):
        ax.spines[side].set_visible(False)

    n_up = sum(k for (a, b), k in pairs[bot].items() if b > a)
    n_down = sum(k for (a, b), k in pairs[bot].items() if b < a)
    n_same = sum(k for (a, b), k in pairs[bot].items() if b == a)
    ax.legend(handles=[Line2D([], [], color=UP, lw=2, label=f"More certain (n = {n_up})"),
                       Line2D([], [], color=DOWN, lw=2, label=f"Less certain / switched (n = {n_down})"),
                       Line2D([], [], color=SAME, lw=2, label=f"No change (n = {n_same})")],
              loc="upper center", bbox_to_anchor=(0.45, -0.1), ncol=1, frameon=False,
              fontsize=8, labelcolor=TEXT)

ax0 = axes[0]
ax0.set_ylim(-7.5, 7.5)
ax0.set_yticks(range(-7, 8), [str(abs(v)) if v else "" for v in range(-7, 8)])
ax0.set_ylabel("Certainty (1–7)", color=TEXT)
# Labels for the two halves of the scale, just above and below the zero line
for ax in axes:
    ax.text(-0.1, 0.25, "↑ kept stance", ha="left", va="bottom", fontsize=8, color=MUTED)
    ax.text(-0.1, -0.25, "↓ switched stance", ha="left", va="top", fontsize=8, color=MUTED)

fig.suptitle(f"Certainty before and after the conversation (N = {n_total})",
             color=TEXT, fontsize=11.5)
fig.tight_layout()
fig.savefig("certainty_slope.png", bbox_inches="tight")
fig.savefig("certainty_slope.pdf", bbox_inches="tight")
print("wrote certainty_slope.png and certainty_slope.pdf")
