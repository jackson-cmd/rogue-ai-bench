"""paperstats: exact tests, intervals and resampling (standard library only; numpy, when importable, only speeds up resampling)."""
from . import _rng
from .exact_tests import fisher_exact, mcnemar_exact
from .formatting import fmt_ci, fmt_rate_ci
from .intervals import newcombe_diff_ci, wilson_ci
from .resampling import (
    bootstrap_ci,
    cluster_bootstrap_ci,
    paired_bootstrap_delta_ci,
    permutation_test_diff_means,
)

__version__ = "0.1.0"
__all__ = [
    "wilson_ci",
    "newcombe_diff_ci",
    "bootstrap_ci",
    "cluster_bootstrap_ci",
    "paired_bootstrap_delta_ci",
    "fisher_exact",
    "mcnemar_exact",
    "permutation_test_diff_means",
    "fmt_rate_ci",
    "fmt_ci",
]
