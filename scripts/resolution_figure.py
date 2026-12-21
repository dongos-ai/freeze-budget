"""Print figure for the verified finite-width lottery comparison."""

from fractions import Fraction
from html import escape
from math import ceil, log2


INK, MUTED, TEAL, RUST = "#122e32", "#425e60", "#00695e", "#a33920"
DATES, WIDTHS, M = 76, 32, 3270


def _data(report):
    """Compare exact panel rates. A shared cap minimizes *after* averaging."""
    days, rows = report["days"], report["widths"]
    if (
        len(days) != DATES
        or len(rows) != WIDTHS
        or report["cases"] != report["exact"]
        or report["cases"] != DATES * WIDTHS
    ):
        raise ValueError("need a complete, certified panel")
    prices = [Fraction(day["lower"]) for day in days.values()]
    if any(not 0 <= b <= M for b in prices):
        raise ValueError("invalid daily lower bound")
    lower = sum(prices) / (M * DATES)
    fixed, capped = [], []
    for q, row in enumerate(rows, 1):
        rate = Fraction(row["mean"])
        best = Fraction(row["common_cap"])
        total = sum(ceil(q * b) for b in prices)
        fixed.append(rate)
        if (
            row["q"] != q
            or row["tickets"] != M * q
            or row["breaches"] != total
            or row["gaps"]
            or rate != Fraction(total, DATES * M * q)
            or best != min(fixed)
            or row["best_common_q"] != fixed.index(best) + 1
        ):
            raise ValueError(f"inconsistent width {q}")
        capped.append(best)
    return lower, fixed, capped


def _decimal(value, places):
    scale = 10**places
    whole, digits = divmod(round(value * scale), scale)
    return f"{whole}.{digits:0{places}d}"


def _x(q):
    return 79 + (q - 1) * 30


def _y(gap):
    # Six equal doublings from 0.25 to 16 extra breaches per million.
    if not Fraction(1, 4) <= gap <= 16:
        raise ValueError("gap outside the logarithmic plotting range")
    return f"{143 + 42 * (4 - log2(gap)):.3f}"


def svg(report):
    """Return a self-contained SVG using verify_resolution.summarize output."""
    lower, fixed, capped = _data(report)
    winner = fixed.index(min(fixed)) + 1
    exact = [(v - lower) * 10**6 for v in fixed]
    budget = [(v - lower) * 10**6 for v in capped]
    # The chart places the annotation in unused space above the right tail.
    # Refuse a different shape rather than cover any point or clip the label.
    if (
        not 23 <= winner <= 30
        or fixed.count(min(fixed)) != 1
        or max(exact[16:]) > 4
        or not any(a < b for a, b in zip(fixed, fixed[1:]))
    ):
        raise ValueError("unexpected minimum or insufficient annotation space")
    bound_pct = _decimal(100 * lower, 8)
    title = "A larger table can raise the minimum breach rate"
    desc = (
        "Log scale. The gap is measured from the proved lower bound for arbitrary "
        "lotteries. Each date has the same weight. The rust dots require the exact "
        "width. The green steps allow any one common width up to that limit. "
        f"Of widths 1 to {WIDTHS}, width {winner} is best at "
        f"{_decimal(100 * min(fixed), 9)}% mean breach probability."
    )
    out = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="1060" height="474" '
        'viewBox="0 0 1060 474" role="img" aria-labelledby="title desc">',
        f'<title id="title">{title}</title><desc id="desc">{desc}</desc>',
        '<rect width="1060" height="474" fill="white"/>',
        '<g font-family="Arial,Helvetica,sans-serif" font-size="22">',
    ]

    def label(x, y, value, color=INK, align="start", *, size=22, bold=False):
        out.append(
            f'<text x="{x}" y="{y}" text-anchor="{align}" fill="{color}" '
            f'font-size="{size}" font-weight="{700 if bold else 400}">{escape(value)}</text>'
        )

    label(18, 36, title, size=31, bold=True)
    label(1040, 35, "76 BTC dates", MUTED, "end", bold=True)
    label(18, 70, f"Extra breaches per million draws above the unrestricted lower bound (≈{bound_pct}%).")
    out.append(
        f'<path d="M18 105h50" stroke="{RUST}" stroke-width="3"/>'
        f'<circle cx="43" cy="105" r="6" fill="{RUST}"/>'
        f'<path d="M325 99h25v12h25" stroke="{TEAL}" stroke-width="5" fill="none"/>'
    )
    label(80, 112, "Width exactly q", RUST, bold=True)
    label(389, 112, "Best common width ≤ q", TEAL, bold=True)
    label(1040, 112, "Log scale · lower is better", MUTED, "end")
    out.append('<rect x="64" y="135" width="960" height="268" fill="#faf8f1"/>')
    for tick in ("16", "8", "4", "2", "1", "0.5", "0.25"):
        y = int(float(_y(Fraction(tick))))
        out.append(f'<path d="M64 {y}H1024" stroke="#cad6d3" stroke-width="1.4"/>')
        label(55, y + 7, tick, MUTED, "end")

    # Steps change only when a new integer width becomes admissible.
    path = f"M{_x(1)} {_y(budget[0])}"
    for q, value in enumerate(budget[1:], 2):
        path += f"H{_x(q)}"
        if value != budget[q - 2]:
            path += f"V{_y(value)}"
    points = " ".join(f"{_x(q)},{_y(v)}" for q, v in enumerate(exact, 1))
    out.append(
        f'<path id="cap" d="{path}" fill="none" stroke="{TEAL}" stroke-width="5" '
        'stroke-linejoin="round"/>'
        f'<polyline id="fixed" points="{points}" fill="none" stroke="{RUST}" '
        'stroke-width="3" stroke-linejoin="round"/>'
    )
    x, y = _x(winner), _y(min(exact))
    out.append(
        f'<path d="M{x} 207V{y}" stroke="{TEAL}" stroke-width="2" stroke-dasharray="5 5"/>'
        f'<circle cx="{x}" cy="{y}" r="11" stroke="{TEAL}" stroke-width="3" fill="white"/>'
    )
    for q, v in enumerate(exact, 1):
        out.append(
            f'<circle id="q{q}" cx="{_x(q)}" cy="{_y(v)}" r="5.5" fill="{RUST}" '
            f'stroke="white" stroke-width="1.5"><title>Width {q} · {_decimal(v, 5)} '
            'extra breaches per million</title></circle>'
        )
    anchor = min(x, 842)
    out.append(f'<rect x="{anchor - 173}" y="146" width="346" height="60" fill="#faf8f1"/>')
    label(anchor, 169, f"Best at q = {winner} · {M * winner:,} tickets", TEAL, "middle", bold=True)
    label(anchor, 197, f"{_decimal(min(exact), 3)} extra per million", INK, "middle")
    for q in (1, 4, 8, 12, 16, 20, 24, 28, 32):
        if abs(winner - q) >= 2:
            label(_x(q), 429, str(q), MUTED, "middle")
    label(x, 429, str(winner), TEAL, "middle", bold=True)
    label(540, 462, "At width q each date has 3,270 × q equally likely tickets.", INK, "middle")
    out.append("</g></svg>")
    return "\n".join(out) + "\n"
