"""Argument validation and exact-arithmetic helpers (private)."""
from __future__ import annotations

import math
import numbers
import operator


def check_conf(conf) -> float:
    if not isinstance(conf, numbers.Real):
        raise TypeError(f"conf must be a real number in (0, 1), got {conf!r}")
    conf = float(conf)
    if not 0.0 < conf < 1.0:          # also rejects nan
        raise ValueError(f"conf must lie strictly between 0 and 1, got {conf!r}")
    return conf


def _check_int(value, name: str, minimum: int) -> int:
    try:
        value = operator.index(value)
    except TypeError:
        raise TypeError(f"{name} must be an int, got {value!r}") from None
    if value < minimum:
        raise ValueError(f"{name} must be >= {minimum}, got {value}")
    return value


def check_iters(iters) -> int:
    return _check_int(iters, "iters", 1)


def check_digits(digits) -> int:
    return _check_int(digits, "digits", 0)


def as_real(value, name: str):
    """A finite real number. Integers stay Python ints so that k / n is exact."""
    if not isinstance(value, numbers.Real):
        raise TypeError(f"{name} must be a real number, got {value!r}")
    if isinstance(value, numbers.Integral):
        return int(value)
    x = float(value)
    if not math.isfinite(x):
        raise ValueError(f"{name} must be finite, got {value!r}")
    return x


def as_count(value, name: str) -> int:
    """A non-negative whole number; integral floats such as 3.0 are accepted."""
    if not isinstance(value, numbers.Real):
        raise TypeError(f"{name} must be a non-negative integer count, got {value!r}")
    if isinstance(value, numbers.Integral):
        count = int(value)
    else:
        x = float(value)
        if not (math.isfinite(x) and x.is_integer()):
            raise ValueError(f"{name} must be a whole number, got {value!r}")
        count = int(x)
    if count < 0:
        raise ValueError(f"{name} must be >= 0, got {value!r}")
    return count


def scaled_ints(values, name: str = "values") -> tuple[list[int], int]:
    """Write finite reals exactly as integers over one power of two.

    Returns ``(ints, shift)`` with ``values[i] == ints[i] / 2**shift`` exactly
    (every finite double is a dyadic rational). Sums of ``ints`` are exact, so a
    mean computed as ``sum(ints) / (n << shift)`` is correctly rounded and does
    not depend on summation order, record order, or numpy.
    """
    parts = []
    shift = 0
    for i, v in enumerate(values):
        if not isinstance(v, numbers.Real):
            raise TypeError(f"{name}[{i}] must be a real number, got {v!r}")
        if isinstance(v, numbers.Integral):
            num, exp = int(v), 0
        else:
            x = float(v)
            if not math.isfinite(x):
                raise ValueError(f"{name}[{i}] must be finite, got {v!r}")
            num, den = x.as_integer_ratio()
            exp = den.bit_length() - 1          # den is a power of two
        parts.append((num, exp))
        if exp > shift:
            shift = exp
    return [num << (shift - exp) for num, exp in parts], shift


def finite_stat(value, what: str = "stat") -> float:
    try:
        x = float(value)
    except (TypeError, ValueError):
        raise TypeError(f"{what} must return a real number, got {value!r}") from None
    if not math.isfinite(x):
        raise ValueError(f"{what} returned a non-finite value: {value!r}")
    return x


def percentile(sorted_values, q: float) -> float:
    """Linear-interpolation percentile: numpy.percentile's default, R type 7."""
    h = (len(sorted_values) - 1) * q
    i = math.floor(h)
    if i + 1 >= len(sorted_values):
        return float(sorted_values[-1])
    a, b = sorted_values[i], sorted_values[i + 1]
    return a + (b - a) * (h - i)


def percentile_interval(dist, conf: float) -> tuple[float, float]:
    xs = sorted(dist)
    alpha = (1.0 - conf) / 2.0
    return percentile(xs, alpha), percentile(xs, 1.0 - alpha)
