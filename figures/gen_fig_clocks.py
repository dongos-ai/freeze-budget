"""Draw the README from the exact nine-start prices in the saved schedule ledger.

From the repository root, run python figures/gen_fig_clocks.py to print the
counts. Add --render to write the PNG and PDF (Matplotlib 3.10.3). The separate
verify_cross.py checks each price against the probabilities and solves the
scheduling problem again.
"""

import argparse
from datetime import date, timedelta
import gzip
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ARCHIVE = HERE.parent / "results" / "lead" / "schedules.json.gz"
ORDINARY, EARLY, BOTH = range(3), range(3, 6), range(6)
SCENARIOS = {
    "Own three": (ORDINARY, EARLY),
    "Early three": (EARLY, EARLY),
    "Ordinary three": (ORDINARY, ORDINARY),
    "All six": (BOTH, BOTH),
}
SYMBOLS = ("BTCUSDT", "ETHUSDT")
DATES = [date(2026, 10, 1) + timedelta(days=i) for i in range(76)]


def early_wins(row, sets):
    """Common positive denominator for both clocks, so compare integer numerators."""
    prices = []
    if int(row["unit"]) <= 0:
        raise ValueError("Nonpositive price denominator")
    for clock, group in zip(("ordinary", "early"), sets, strict=True):
        items = row[clock]
        if [item["expert"] for item in items] != list(BOTH):
            raise ValueError("Missing or reordered experts")
        prices.append(max(int(items[i]["price"]) for i in group))
    if prices[1] == prices[0]:
        raise ValueError("A tie requires another mark on the chart")
    return prices[1] < prices[0]


def read_panel():
    with gzip.open(ARCHIVE, "rt", encoding="ascii") as stream:
        data = json.load(stream)
    for symbol in SYMBOLS:
        if [date.fromisoformat(r["date"]) for r in data[symbol]] != DATES:
            raise ValueError(f"Calendar mismatch for {symbol}")
    return {
        label: [[early_wins(r, sets) for r in data[s]] for s in SYMBOLS]
        for label, sets in SCENARIOS.items()
    }


def render(panel):
    import matplotlib as mpl

    mpl.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import Rectangle

    ink, muted, rule = "#112D37", "#415B67", "#C7D5D7"
    blue, orange, paper = "#0072B2", "#D55E00", "#FAFBF9"
    mpl.rcParams.update({"font.family": "DejaVu Sans", "pdf.fonttype": 42})
    fig = plt.figure(figsize=(9.6, 4.22), facecolor=paper)
    ax = fig.add_axes((0, 0, 1, 1), xlim=(0, 960), ylim=(422, 0))
    ax.set_axis_off()

    def text(x, y, s, size=11, color=ink, bold=False, align="left"):
        ax.text(
            x,
            y,
            s,
            fontsize=size,
            fontweight="bold" if bold else "normal",
            ha=align,
            va="center",
            color=color,
        )

    def line(x, y, x2, y2):
        ax.plot([x, x2], [y, y2], lw=0.65, color=rule, zorder=0)

    text(24, 33, "Who had lower worst-case regret?", 17, bold=True)
    for x, label, color in ((599, "Early", blue), (740, "Ordinary", orange)):
        ax.add_patch(Rectangle((x, 24), 17, 17, facecolor=color))
        text(x + 27, 33, label, 12, bold=True)
    text(24, 75, "Comparison set", 10, muted, True)
    text(242, 75, "One column per date", 10, muted, True)
    text(936, 75, "Early wins", 10, muted, True, "right")
    start, step = 242, 7.5
    for j, (name, rows) in enumerate(panel.items()):
        y = 126 + 69 * j
        line(24, y - 34.5, 936, y - 34.5)
        text(24, y, name, 11, bold=True)
        for r, bits in enumerate(rows):
            top = y - 22 + r * 23
            text(230, top + 10.5, SYMBOLS[r][:3], 9.5, muted, True, "right")
            for i, win in enumerate(bits):
                ax.add_patch(
                    Rectangle(
                        (start + i * step, top),
                        step - 0.9,
                        21,
                        facecolor=blue if win else orange,
                        edgecolor="none",
                    )
                )
        text(936, y, f"{sum(map(sum, rows))} / {sum(map(len, rows))}", 13, ink, True, "right")
    line(24, 367.5, 936, 367.5)
    text(24, 394, "Bybit  ·  2026", 10.5, muted, True)
    for i, label, anchor in (
        (0, "1 Oct", "left"),
        (31, "1 Nov", "center"),
        (38, "8 Nov", "center"),
        (61, "1 Dec", "center"),
        (75, "15 Dec", "right"),
    ):
        x = start + (i + 0.45) * step
        if i == 38:
            ax.plot([x, x], [356, 379], color=blue, lw=1.1)
            text(x, 394, label, 10, blue, True, anchor)
        else:
            line(x, 368, x, 376)
            text(x, 394, label, 9.5, muted, False, anchor)
    fig.savefig(HERE / "clocks.png", dpi=300)
    fig.savefig(HERE / "clocks.pdf", metadata={"CreationDate": None, "ModDate": None})
    plt.close(fig)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--render", action="store_true")
    args = p.parse_args()
    panel = read_panel()
    for label, rows in panel.items():
        print(
            f"{label:<16} BTC {sum(rows[0]):2}   ETH {sum(rows[1]):2}   Total {sum(map(sum, rows))}"
        )
    for symbol, own, both in zip(SYMBOLS, panel["Own three"], panel["All six"], strict=True):
        same = [str(d) for d, a, b in zip(DATES, own, both, strict=True) if a == b]
        print(f"{symbol} unchanged rankings: {', '.join(same) or 'none'}")
    if args.render:
        render(panel)


if __name__ == "__main__":
    main()
