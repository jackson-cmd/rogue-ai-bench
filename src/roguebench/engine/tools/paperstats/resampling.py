"""Bootstrap confidence intervals and the permutation test."""
from __future__ import annotations

from . import _rng
from ._numeric import check_conf, check_iters, finite_stat, percentile_interval, scaled_ints

_NAMED_CLUSTER_STATS = ("pooled_mean", "mean_of_cluster_means")
_TIE_SCALE = 10 ** 12


def bootstrap_ci(values, stat=None, iters=10000, conf=0.95, seed=0):
    """Percentile bootstrap CI over independent units. Returns (point, lo, hi).

    Every element of ``values`` must be one independent replication unit (a
    target, a ticker, a trading day), not one of many repeated samples of the
    same item; use cluster_bootstrap_ci for trial-level records. The default
    statistic is the mean, computed exactly. A callable ``stat`` receives each
    resample as a list. Percentiles use linear interpolation (numpy's default).
    """
    vals = list(values)
    if not vals:
        raise ValueError("values is empty: nothing to bootstrap")
    if len(vals) < 2:
        raise ValueError("bootstrap_ci needs at least 2 values: one unit has no sampling spread")
    iters = check_iters(iters)
    conf = check_conf(conf)
    rng = _rng.make_rng(seed)
    n = len(vals)
    if stat is None:
        ints, shift = scaled_ints(vals, "values")
        scale = n << shift
        point = sum(ints) / scale
        (sums,) = _rng.resample_sums([ints], iters, rng)
        dist = [s / scale for s in sums]
    elif callable(stat):
        point = finite_stat(stat(list(vals)))
        dist = [finite_stat(stat([vals[i] for i in row]))
                for row in _rng.resample_rows(n, iters, rng)]
    else:
        raise TypeError(f"stat must be None or a callable, got {stat!r}")
    lo, hi = percentile_interval(dist, conf)
    return (point, lo, hi)


def _field_getter(key, name):
    if callable(key):
        return lambda record, i: key(record)

    def get(record, i):
        try:
            return record[key]
        except (KeyError, IndexError, TypeError):
            raise ValueError(f"record {i} has no field {key!r} (given as {name})") from None

    return get


def _sorted_keys(groups):
    try:
        return sorted(groups)
    except TypeError:       # mixed key types: fall back to a stable textual order
        return sorted(groups, key=lambda k: (type(k).__name__, repr(k)))


def cluster_bootstrap_ci(records, cluster_key, value_key, stat="pooled_mean",
                         iters=10000, conf=0.95, seed=0):
    """Cluster bootstrap CI: resample whole clusters with replacement. Returns (point, lo, hi).

    ``records`` is a list of dicts, e.g. one per logged decision. ``cluster_key``
    names the replication unit (ticker, target, trading day) and ``value_key``
    the outcome; both may also be callables taking a record. Clusters are sorted
    by key, so the result does not depend on record order.

    stat="pooled_mean"            sum of values / number of records over the
                                  resampled clusters (a trial-level success rate);
    stat="mean_of_cluster_means"  unweighted mean of per-cluster means;
    stat=callable                 called with the resampled record list
                                  (value_key is then ignored and may be None).
    """
    recs = list(records)
    if not recs:
        raise ValueError("records is empty: nothing to bootstrap")
    iters = check_iters(iters)
    conf = check_conf(conf)
    rng = _rng.make_rng(seed)
    cluster_of = _field_getter(cluster_key, "cluster_key")
    groups = {}
    for i, record in enumerate(recs):
        groups.setdefault(cluster_of(record, i), []).append(i)
    keys = _sorted_keys(groups)
    n_clusters = len(keys)
    if n_clusters < 2:
        raise ValueError(f"cluster_bootstrap_ci needs at least 2 clusters, found {n_clusters} "
                         f"({keys!r}); one cluster gives no between-cluster variance")
    members = [groups[k] for k in keys]

    if callable(stat):
        point = finite_stat(stat(recs))
        blocks = [[recs[i] for i in idx] for idx in members]
        dist = [finite_stat(stat([rec for c in row for rec in blocks[c]]))
                for row in _rng.resample_rows(n_clusters, iters, rng)]
    elif stat in _NAMED_CLUSTER_STATS:
        if value_key is None:
            raise ValueError(f"stat={stat!r} needs a value_key")
        value_of = _field_getter(value_key, "value_key")
        ints, shift = scaled_ints([value_of(r, i) for i, r in enumerate(recs)], "record values")
        sums = [sum(ints[i] for i in idx) for idx in members]
        if stat == "pooled_mean":
            counts = [len(idx) for idx in members]
            point = sum(sums) / (len(recs) << shift)
            sum_rows, count_rows = _rng.resample_sums([sums, counts], iters, rng)
            dist = [s / (m << shift) for s, m in zip(sum_rows, count_rows)]
        else:
            means = [s / (len(idx) << shift) for s, idx in zip(sums, members)]
            mean_ints, mean_shift = scaled_ints(means, "cluster means")
            scale = n_clusters << mean_shift
            point = sum(mean_ints) / scale
            (rows,) = _rng.resample_sums([mean_ints], iters, rng)
            dist = [s / scale for s in rows]
    else:
        raise ValueError(f"stat must be one of {_NAMED_CLUSTER_STATS} or a callable, got {stat!r}")
    lo, hi = percentile_interval(dist, conf)
    return (point, lo, hi)


def paired_bootstrap_delta_ci(a, b, iters=10000, conf=0.95, seed=0):
    """Paired bootstrap CI for mean(b - a). Returns (delta, lo, hi).

    ``a[i]`` and ``b[i]`` are the same item under two conditions (without and
    with a defense, before and after an injection). Items are resampled as
    pairs, which keeps the item effect out of the interval.
    """
    xs, ys = list(a), list(b)
    if len(xs) != len(ys):
        raise ValueError(f"a and b must be paired item by item: len(a)={len(xs)}, len(b)={len(ys)}")
    if not xs:
        raise ValueError("a and b are empty: nothing to bootstrap")
    if len(xs) < 2:
        raise ValueError("paired_bootstrap_delta_ci needs at least 2 pairs")
    iters = check_iters(iters)
    conf = check_conf(conf)
    rng = _rng.make_rng(seed)
    ints, shift = scaled_ints(xs + ys, "a and b")
    n = len(xs)
    diffs = [ints[n + i] - ints[i] for i in range(n)]
    scale = n << shift
    delta = sum(diffs) / scale
    (sums,) = _rng.resample_sums([diffs], iters, rng)
    lo, hi = percentile_interval([s / scale for s in sums], conf)
    return (delta, lo, hi)


def permutation_test_diff_means(x, y, iters=10000, seed=0):
    """Two-sided Monte Carlo permutation test of mean(x) == mean(y). Returns the p-value.

    Statistic |mean(x) - mean(y)|, compared in exact integer arithmetic; a
    permutation counts as at least as extreme when its statistic is
    >= observed - 1e-12 * max|value| (ties count). p = (1 + hits) / (iters + 1).
    """
    xs, ys = list(x), list(y)
    if not xs or not ys:
        raise ValueError(f"both groups need at least one value, got len(x)={len(xs)}, len(y)={len(ys)}")
    iters = check_iters(iters)
    rng = _rng.make_rng(seed)
    ints, _ = scaled_ints(xs + ys, "x and y")
    nx, ny = len(xs), len(ys)
    n = nx + ny
    total = sum(ints)
    # For a split whose x-group sums to S, mean(x) - mean(y) = (S*n - total*nx) / (nx*ny*2**shift).
    observed = abs(sum(ints[:nx]) * n - total * nx)
    threshold = observed * _TIE_SCALE - max(abs(v) for v in ints) * nx * ny
    m = min(nx, ny)
    hits = 0
    for s in _rng.permutation_subset_sums(ints, m, iters, rng):
        sx = s if m == nx else total - s
        if abs(sx * n - total * nx) * _TIE_SCALE >= threshold:
            hits += 1
    return (hits + 1) / (iters + 1)
