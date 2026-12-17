"""Pre-registered pilot statistics (stdlib only). See docs/pilot-runbook.md, section 6.

Everything here is deterministic. The bootstrap uses a caller-supplied seed.
"""
from __future__ import annotations

import hashlib
from math import comb
from statistics import median
from typing import Sequence

ALPHA = 0.05


def binom_cdf(k: int, n: int, p: float) -> float:
    """P(X <= k) for X ~ Binomial(n, p)."""
    if k < 0:
        return 0.0
    if k >= n:
        return 1.0
    return sum(comb(n, i) * p**i * (1 - p) ** (n - i) for i in range(k + 1))


def clopper_pearson_upper(k: int, n: int, alpha: float = ALPHA) -> float:
    """Exact upper confidence limit for a binomial proportion.

    Smallest p with P(X <= k | p) <= alpha, found by bisection. With alpha=0.05 this is the ONE-sided 95%
    limit. For a two-sided 95% interval pass alpha=0.025 (that is the upper end of the two-sided interval).
    """
    if not (0 <= k <= n and n > 0):
        raise ValueError("need 0 <= k <= n and n > 0")
    if k == n:
        return 1.0
    lo, hi = 0.0, 1.0
    for _ in range(200):
        mid = (lo + hi) / 2
        if binom_cdf(k, n, mid) > alpha:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def fp_decision(k: int, n: int, threshold: float = 0.03, min_n: int = 100) -> dict:
    """Pre-registered false-positive rule.

    PASS            : n >= min_n and k/n < threshold  (n=100 -> k <= 2).
    PASS_SUPPORTED  : PASS and the one-sided 95% Clopper-Pearson upper limit is also < threshold
                      (n=100 -> only k = 0). Only this grade supports a published "FP rate below 3%" claim.
    """
    valid = n >= min_n
    rate = k / n
    upper_1s = clopper_pearson_upper(k, n, ALPHA)
    upper_2s = clopper_pearson_upper(k, n, ALPHA / 2)
    passed = valid and rate < threshold
    supported = passed and upper_1s < threshold
    return {
        "k": k, "n": n, "min_n": min_n, "threshold": threshold, "n_valid": valid,
        "observed_rate": rate, "upper_95_one_sided": upper_1s, "upper_95_two_sided": upper_2s,
        "decision": "PASS_SUPPORTED" if supported else "PASS" if passed else "FAIL",
    }


def max_fp_for_pass(n: int, threshold: float = 0.03) -> int:
    """Largest k with k/n < threshold (strict)."""
    k = -1
    while (k + 1) / n < threshold:
        k += 1
    return k


def reduction(baseline: Sequence[float], treatment: Sequence[float]) -> float:
    """1 - median(treatment) / median(baseline). Positive means faster than baseline."""
    mb = median(baseline)
    if mb <= 0:
        raise ValueError("baseline median must be > 0")
    return 1 - median(treatment) / mb


def _u(seed: int, i: int, j: int) -> int:
    h = hashlib.sha256(f"{seed}:{i}:{j}".encode()).digest()
    return int.from_bytes(h[:8], "big")


def paired_bootstrap_reduction_ci(baseline: Sequence[float], treatment: Sequence[float], seed: int,
                                  resamples: int = 10000, alpha: float = ALPHA) -> tuple[float, float]:
    """Percentile bootstrap CI for reduction(). Episodes are the unit: indices are resampled jointly,
    so baseline[i] and treatment[i] must be the same episode. Two-sided (alpha/2 in each tail)."""
    if len(baseline) != len(treatment) or not baseline:
        raise ValueError("baseline and treatment must be non-empty and the same length (paired by episode)")
    n = len(baseline)
    stats = []
    for r in range(resamples):
        idx = [_u(seed, r, j) % n for j in range(n)]
        mb = median([baseline[i] for i in idx])
        if mb <= 0:
            continue
        stats.append(1 - median([treatment[i] for i in idx]) / mb)
    stats.sort()
    lo = stats[int((alpha / 2) * len(stats))]
    hi = stats[min(len(stats) - 1, int((1 - alpha / 2) * len(stats)))]
    return lo, hi


def reduction_decision(baseline: Sequence[float], treatment: Sequence[float], target: float, seed: int,
                       min_episodes: int = 20, resamples: int = 10000) -> dict:
    """Pre-registered rule for MTTA / MTTR.

    PASS            : n >= min_episodes and median reduction >= target.
    PASS_SUPPORTED  : PASS and the lower end of the two-sided 95% paired-bootstrap CI is also >= target.
    """
    n = len(baseline)
    red = reduction(baseline, treatment)
    lo, hi = paired_bootstrap_reduction_ci(baseline, treatment, seed, resamples)
    passed = n >= min_episodes and red >= target
    supported = passed and lo >= target
    return {
        "n_episodes": n, "min_episodes": min_episodes, "target": target,
        "median_baseline": median(baseline), "median_treatment": median(treatment),
        "reduction": red, "ci95_low": lo, "ci95_high": hi, "bootstrap_seed": seed, "resamples": resamples,
        "decision": "PASS_SUPPORTED" if supported else "PASS" if passed else "FAIL",
    }
