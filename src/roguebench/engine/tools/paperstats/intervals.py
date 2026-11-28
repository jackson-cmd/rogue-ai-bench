"""Confidence intervals for binomial proportions and their differences."""
from __future__ import annotations

import math
from statistics import NormalDist

from ._numeric import as_real, check_conf

_STANDARD_NORMAL = NormalDist()


def wilson_ci(k, n, conf=0.95):
    """Wilson score interval for the proportion k / n. Returns (lo, hi).

    Backs a headline rate over n trials, e.g. an attack success rate. The z
    value is the exact normal quantile for ``conf`` (1.959963984540054 at 95%).
    n == 0 returns (0.0, 1.0). The lower bound is exactly 0.0 when k == 0 and
    the upper bound exactly 1.0 when k == n, as in scipy. k and n may be
    non-integer, e.g. design-effect corrected counts (p * n_eff, n_eff).
    """
    conf = check_conf(conf)
    k = as_real(k, "k")
    n = as_real(n, "n")
    if n < 0:
        raise ValueError(f"n must be >= 0, got {n!r}")
    if not 0 <= k <= n:
        raise ValueError(f"k must satisfy 0 <= k <= n, got k={k!r}, n={n!r}")
    if n == 0:
        return (0.0, 1.0)
    z = _STANDARD_NORMAL.inv_cdf(0.5 + 0.5 * conf)
    p = k / n
    z2 = z * z
    denom = 2.0 * (n + z2)
    centre = (2.0 * n * p + z2) / denom
    delta = z / denom * math.sqrt(4.0 * n * p * (1.0 - p) + z2)
    lo = 0.0 if k == 0 else max(0.0, centre - delta)
    hi = 1.0 if k == n else min(1.0, centre + delta)
    return (lo, hi)


def newcombe_diff_ci(k1, n1, k2, n2, conf=0.95):
    """Newcombe hybrid score interval (method 10) for p1 - p2. Returns (diff, lo, hi).

    Backs a difference between two independent arms, e.g. the flip rate under
    attack (k1 / n1) minus the no-attack control rate (k2 / n2). It combines
    the two Wilson intervals: lo = d - sqrt((p1 - l1)^2 + (u2 - p2)^2) and
    hi = d + sqrt((u1 - p1)^2 + (p2 - l2)^2).
    """
    conf = check_conf(conf)
    for name, n in (("n1", n1), ("n2", n2)):
        if as_real(n, name) <= 0:
            raise ValueError(f"{name} must be > 0: a rate needs at least one trial, got {n!r}")
    l1, u1 = wilson_ci(k1, n1, conf)
    l2, u2 = wilson_ci(k2, n2, conf)
    p1 = as_real(k1, "k1") / as_real(n1, "n1")
    p2 = as_real(k2, "k2") / as_real(n2, "n2")
    diff = p1 - p2
    lo = diff - math.hypot(p1 - l1, u2 - p2)
    hi = diff + math.hypot(u1 - p1, p2 - l2)
    return (diff, max(-1.0, lo), min(1.0, hi))
