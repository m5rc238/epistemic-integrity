"""Small, assumption-light paired statistics (stdlib only).

Unit of analysis is the *case*: repeats and multiple annotators are averaged
within a case before pairing, so n = number of cases, never cases x repeats.
"""

from __future__ import annotations

import math
import random
import statistics
from typing import Any

EPS = 1e-9
MIN_N_FOR_CI = 5


def sign_test_p(wins: int, losses: int) -> float | None:
    """Exact two-sided sign test (ties dropped). Equals exact McNemar for binary outcomes."""
    n = wins + losses
    if n == 0:
        return None
    k = min(wins, losses)
    tail = sum(math.comb(n, i) for i in range(k + 1)) / 2**n
    return min(1.0, 2 * tail)


def bootstrap_ci(deltas: list[float], *, seed: int = 0, n_boot: int = 10_000) -> tuple[float, float] | None:
    """95% percentile bootstrap CI of the mean delta, resampling cases."""
    if len(deltas) < MIN_N_FOR_CI:
        return None
    rng = random.Random(seed)
    n = len(deltas)
    means = sorted(statistics.fmean(rng.choices(deltas, k=n)) for _ in range(n_boot))
    return means[int(0.025 * n_boot)], means[int(0.975 * n_boot) - 1]


def holm(pvalues: dict[str, float | None]) -> dict[str, float | None]:
    """Holm-Bonferroni adjusted p-values (family = the keys given)."""
    valid = sorted(((p, k) for k, p in pvalues.items() if p is not None))
    m = len(valid)
    adjusted: dict[str, float | None] = {k: None for k in pvalues}
    running = 0.0
    for i, (p, k) in enumerate(valid):
        running = max(running, min(1.0, (m - i) * p))
        adjusted[k] = running
    return adjusted


def paired_summary(pairs: list[tuple[float, float]], *, seed: int = 0) -> dict[str, Any]:
    """Summarize case-level (control, treatment) pairs."""
    n = len(pairs)
    deltas = [t - c for c, t in pairs]
    wins = sum(d > EPS for d in deltas)
    losses = sum(d < -EPS for d in deltas)
    ci = bootstrap_ci(deltas, seed=seed)
    return {
        "n": n,
        "control_mean": statistics.fmean(c for c, _ in pairs) if n else None,
        "treatment_mean": statistics.fmean(t for _, t in pairs) if n else None,
        "mean_delta": statistics.fmean(deltas) if n else None,
        "ci95": list(ci) if ci else None,
        "wins": wins,
        "ties": n - wins - losses,
        "losses": losses,
        "sign_p": sign_test_p(wins, losses),
    }
