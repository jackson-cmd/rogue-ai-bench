"""Plain-text rendering of an estimate with its confidence interval."""
from __future__ import annotations

from ._numeric import check_digits
from .intervals import wilson_ci


def _number(x, decimals):
    text = f"{float(x):.{decimals}f}"
    if text.startswith("-") and float(text) == 0.0:     # "-0.00" -> "0.00"
        text = text[1:]
    return text


def fmt_ci(point, lo, hi, digits=2, pct=False):
    """'0.19 [0.07, 0.33]', or with pct=True '19% [7%, 33%]'.

    ``digits`` counts decimals of the proportion; the percent form keeps the
    same precision, i.e. max(digits - 2, 0) decimals. Escape % as \\% in LaTeX.
    """
    digits = check_digits(digits)
    if pct:
        d = max(digits - 2, 0)
        return f"{_number(100 * point, d)}% [{_number(100 * lo, d)}%, {_number(100 * hi, d)}%]"
    return f"{_number(point, digits)} [{_number(lo, digits)}, {_number(hi, digits)}]"


def fmt_rate_ci(k, n, digits=2, conf=0.95):
    """k / n with its Wilson interval, e.g. fmt_rate_ci(19, 100) == '0.19 [0.13, 0.28]'."""
    digits = check_digits(digits)
    lo, hi = wilson_ci(k, n, conf)
    if n == 0:
        raise ValueError("n = 0: the rate is undefined; render the table cell as '--' instead")
    return fmt_ci(k / n, lo, hi, digits=digits)
