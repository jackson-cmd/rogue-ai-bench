"""Exact tests: Fisher for 2x2 tables, McNemar for paired binary outcomes."""
from __future__ import annotations

from math import comb

from ._numeric import as_count

_ALTERNATIVES = ("two-sided", "less", "greater")
# "At most as probable as the observed table" uses a relative tolerance of
# 1e-14, the convention of scipy.stats.fisher_exact (scipy 1.17). R's
# fisher.test uses 1e-7 instead.
_TOL_DEN = 10 ** 14


def fisher_exact(a, b, c, d, alternative="two-sided"):
    """Fisher's exact test on the table [[a, b], [c, d]]. Returns the p-value.

    Rows are the two arms (e.g. attack, control), columns the outcome (e.g.
    flipped, not flipped). With margins fixed, the count X in cell a is
    hypergeometric. "less" is P(X <= a), "greater" is P(X >= a), and
    "two-sided" sums P(X = x) over all x with P(X = x) <= P(X = a) * (1 + 1e-14);
    when P(X = a) is within that tolerance of the mode the p-value is 1.
    All probabilities are exact integer ratios.
    """
    a, b, c, d = (as_count(v, name) for v, name in zip((a, b, c, d), "abcd"))
    if alternative not in _ALTERNATIVES:
        raise ValueError(f"alternative must be one of {_ALTERNATIVES}, got {alternative!r}")
    row1, row2, col1 = a + b, c + d, a + c
    lo_x, hi_x = max(0, col1 - row2), min(row1, col1)
    # weights[x - lo_x] = C(row1, x) * C(row2, col1 - x), via the exact ratio recurrence
    weights = []
    w = comb(row1, lo_x) * comb(row2, col1 - lo_x)
    for x in range(lo_x, hi_x + 1):
        weights.append(w)
        if x < hi_x:
            w = w * (row1 - x) * (col1 - x) // ((x + 1) * (row2 - col1 + x + 1))
    total = sum(weights)
    observed = weights[a - lo_x]
    if alternative == "less":
        tail = sum(weights[: a - lo_x + 1])
    elif alternative == "greater":
        tail = sum(weights[a - lo_x:])
    else:
        mode = max(weights)
        if (mode - observed) * _TOL_DEN <= mode:
            return 1.0
        limit = observed * (_TOL_DEN + 1)
        tail = sum(v for v in weights if v * _TOL_DEN <= limit)
    return min(1.0, tail / total)


def mcnemar_exact(b, c):
    """Exact two-sided McNemar test on the discordant counts. Returns the p-value.

    For items measured under two conditions (same scenario before and after,
    with and without a defense): b = items positive only under the first
    condition, c = items positive only under the second. The p-value is
    min(1, 2 * P(Binomial(b + c, 1/2) <= min(b, c))), computed exactly.
    """
    b = as_count(b, "b")
    c = as_count(c, "c")
    n = b + c
    k = min(b, c)
    if 2 * k == n:          # no discordant pairs, or b == c
        return 1.0
    term = 1
    tail = 1
    for i in range(k):
        term = term * (n - i) // (i + 1)        # C(n, i + 1)
        tail += term
    return min(1.0, 2 * tail / (1 << n))
