"""Random draws shared by the resampling functions (private).

Every routine consumes the Mersenne Twister stream of ``random.Random(seed)``,
one double ``u = rng.random()`` at a time, row by row:

* bootstrap resample of n units: index ``floor(u * n)`` for each draw;
* permutation: partial Fisher-Yates shuffle restarted from the original order
  in every iteration, swapping position i with ``i + floor(u * (n - i))``.

When numpy is importable the doubles come from numpy's legacy MT19937 after
the Python generator state has been copied into it, which gives the same
doubles bit for bit. Sums over drawn values are exact integer sums (values are
scaled to integers first, see ``_numeric.scaled_ints``); numpy adds them in
30-bit limbs so int64 never overflows. Results are therefore identical with
and without numpy. Set PAPERSTATS_PURE_PYTHON=1 to switch numpy off.
"""
from __future__ import annotations

import operator
import os
import random

FORCE_PURE_PYTHON = os.environ.get("PAPERSTATS_PURE_PYTHON", "").strip() not in ("", "0")
CHUNK_ELEMENTS = 1 << 21        # doubles per numpy block, bounds memory use

_LIMB_BITS = 30
_LIMB_MASK = (1 << _LIMB_BITS) - 1
_numpy_module = None
_numpy_checked = False


def numpy_or_none():
    """The numpy module when it is importable and not disabled, else None."""
    global _numpy_module, _numpy_checked
    if FORCE_PURE_PYTHON:
        return None
    if not _numpy_checked:
        _numpy_checked = True
        try:
            import numpy
        except Exception:           # absent or broken install: stay on pure Python
            numpy = None
        _numpy_module = numpy
    return _numpy_module


def make_rng(seed) -> random.Random:
    # Negative seeds are rejected because random.Random(-s) and random.Random(s)
    # produce the same stream.
    if isinstance(seed, bool):
        raise ValueError(f"seed must be a non-negative int, got {seed!r}")
    try:
        seed = operator.index(seed)
    except TypeError:
        raise ValueError(f"seed must be a non-negative int, got {seed!r}") from None
    if seed < 0:
        raise ValueError(f"seed must be a non-negative int, got {seed!r}")
    return random.Random(seed)


def _to_numpy(np, rng):
    key = rng.getstate()[1]
    gen = np.random.RandomState(0)
    gen.set_state(("MT19937", np.array(key[:624], dtype=np.uint32), key[624]))
    return gen


def _back_to_python(rng, gen):
    _, key, pos = gen.get_state()[:3]
    version, _, gauss_next = rng.getstate()
    rng.setstate((version, tuple(int(k) for k in key) + (int(pos),), gauss_next))


def _limbs(values):
    """Split Python ints into 30-bit limbs: v == sum(limb_i[v] << 30 * i)."""
    width = max(abs(v).bit_length() for v in values) + 1          # + sign bit
    count = -(-width // _LIMB_BITS)
    limbs = [[(v >> (_LIMB_BITS * i)) & _LIMB_MASK for v in values] for i in range(count - 1)]
    limbs.append([v >> (_LIMB_BITS * (count - 1)) for v in values])   # signed top limb
    return limbs


def _exact_row_sums(limb_arrays, idx):
    """sum(values[j] for j in idx[r]) for every row r, as exact Python ints."""
    totals = limb_arrays[0][idx].sum(axis=1).tolist()
    for i in range(1, len(limb_arrays)):
        shift = _LIMB_BITS * i
        part = limb_arrays[i][idx].sum(axis=1).tolist()
        totals = [t + (p << shift) for t, p in zip(totals, part)]
    return totals


def resample_sums(columns, iters, rng):
    """For ``iters`` bootstrap resamples of n = len(columns[0]) indices, return
    per column the exact integer sum of that column over each resample."""
    n = len(columns[0])
    scale = float(n)
    out = [[] for _ in columns]
    np = numpy_or_none()
    if np is None:
        rnd = rng.random
        getters = [col.__getitem__ for col in columns]
        for _ in range(iters):
            idx = [int(rnd() * scale) for _ in range(n)]
            for acc, get in zip(out, getters):
                acc.append(sum(map(get, idx)))
        return out
    gen = _to_numpy(np, rng)
    limb_arrays = [[np.array(limb, dtype=np.int64) for limb in _limbs(col)] for col in columns]
    rows = max(1, CHUNK_ELEMENTS // n)
    done = 0
    while done < iters:
        r = min(rows, iters - done)
        idx = (gen.random_sample((r, n)) * scale).astype(np.int64)
        for acc, arrays in zip(out, limb_arrays):
            acc.extend(_exact_row_sums(arrays, idx))
        done += r
    _back_to_python(rng, gen)
    return out


def resample_rows(n, iters, rng):
    """Yield the index list of each bootstrap resample; same draws as resample_sums."""
    scale = float(n)
    np = numpy_or_none()
    if np is None:
        rnd = rng.random
        for _ in range(iters):
            yield [int(rnd() * scale) for _ in range(n)]
        return
    gen = _to_numpy(np, rng)
    rows = max(1, CHUNK_ELEMENTS // n)
    done = 0
    while done < iters:
        r = min(rows, iters - done)
        idx = (gen.random_sample((r, n)) * scale).astype(np.int64)
        yield from idx.tolist()
        done += r
    _back_to_python(rng, gen)


def permutation_subset_sums(values, m, iters, rng):
    """Exact sum of the first m entries of ``values`` after a partial
    Fisher-Yates shuffle that restarts from the original order each iteration."""
    n = len(values)
    np = numpy_or_none()
    if np is None:
        arr = list(values)
        rnd = rng.random
        out = []
        for _ in range(iters):
            swaps = []
            total = 0
            for i in range(m):
                j = i + int(rnd() * (n - i))
                arr[i], arr[j] = arr[j], arr[i]
                total += arr[i]
                swaps.append(j)
            for i in range(m - 1, -1, -1):          # undo: back to the original order
                j = swaps[i]
                arr[i], arr[j] = arr[j], arr[i]
            out.append(total)
        return out
    gen = _to_numpy(np, rng)
    limb_arrays = [np.array(limb, dtype=np.int64) for limb in _limbs(values)]
    spans = np.arange(n, n - m, -1).astype(np.float64)            # n - i for i < m
    rows = max(1, CHUNK_ELEMENTS // n)
    out = []
    done = 0
    while done < iters:
        r = min(rows, iters - done)
        jumps = (gen.random_sample((r, m)) * spans).astype(np.int64)
        perm = np.tile(np.arange(n, dtype=np.int64), (r, 1))
        row_ids = np.arange(r)
        for i in range(m):
            j = jumps[:, i] + i
            held = perm[row_ids, i].copy()
            perm[row_ids, i] = perm[row_ids, j]
            perm[row_ids, j] = held
        out.extend(_exact_row_sums(limb_arrays, perm[:, :m]))
        done += r
    _back_to_python(rng, gen)
    return out
