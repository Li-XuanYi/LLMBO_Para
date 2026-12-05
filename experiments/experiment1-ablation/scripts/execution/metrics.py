"""Offline-only two-objective metrics and seed-paired statistical helpers."""
from __future__ import annotations

import math

import numpy as np

REFERENCE = (.1, 1.)


def front(points):
    result, best = [], math.inf
    for u, t in sorted(set(tuple(map(float, p)) for p in points)):
        if not (math.isfinite(u) and math.isfinite(t) and u >= 0 and t >= 0):
            raise ValueError("Nonfinite or negative objective")
        if t < best:
            result.append((u, t))
            best = t
    return result


def hv(points, reference=REFERENCE):
    rx, ry = reference
    if any(not math.isfinite(v) or v <= 0 for v in reference):
        raise ValueError("Positive finite HV reference required")
    area, best = 0., ry
    for x, y in front(points):
        if x < rx and y < best:
            area += (rx - x) * (best - y)
            best = y
    value = area / (rx * ry)
    if not -1e-12 <= value <= 1 + 1e-12:
        raise ValueError("Normalized HV outside [0,1]")
    return max(0., min(1., value))


def hv_independent(points, reference=REFERENCE):
    """Vertical strips, independent of the production rectangle sweep."""
    rx, ry = reference
    points = [(u, t) for u, t in points if 0 <= u < rx and 0 <= t < ry]
    edges = sorted({0., rx, *(u for u, _ in points)})
    return math.fsum((b - a) * (ry - min((t for u, t in points if u <= a), default=ry))
                     for a, b in zip(edges, edges[1:])) / (rx * ry)


def distance(points, reference, *, plus=False):
    if not points or not reference:
        return None
    p, r = np.asarray(points, dtype=float) / REFERENCE, np.asarray(reference, dtype=float) / REFERENCE
    if (p.ndim != 2 or p.shape[1] != 2 or r.ndim != 2 or r.shape[1] != 2
            or not np.isfinite(p).all() or not np.isfinite(r).all()):
        raise ValueError("Aligned finite two-objective sets required")
    diff = p[None, :, :] - r[:, None, :]
    if plus:
        diff = np.maximum(diff, 0)
    return float(np.sqrt(np.square(diff).sum(axis=2)).min(axis=1).mean())


def scalar(pair):
    u, t = pair[0] / .1, pair[1]
    return .5 * max(u, t) + .025 * (u + t)


def representative(rows, normalize):
    valid = [r for r in rows if r.get("objectives") is not None]
    return min(valid, key=lambda r: (scalar(r["objectives"]), tuple(normalize(r["parameters"])),
                                     r["evaluation_id"])) if valid else None


def step_auc(xs, ys, start, end):
    """Integrate the quality available after each completed evaluation."""
    if (len(xs) != len(ys) or not xs or start >= end
            or any(b < a for a, b in zip(xs, xs[1:]))):
        raise ValueError("Ordered step-function samples and a positive interval required")
    if xs[0] > start:
        raise ValueError("No quality value is defined at the integration origin")
    current, left, total = None, start, 0.
    for x, y in zip(xs, ys):
        if x <= start:
            current = y
        elif x < end:
            total += (x - left) * current
            current, left = y, x
        else:
            break
    return (total + (end - left) * current) / (end - start)


def step_value(xs, ys, budget):
    result = None
    for x, y in zip(xs, ys):
        if x > budget:
            break
        result = y
    return result


def paired_statistics(left, right, *, higher=True, resamples=20000, permutations=100000):
    """Pair by seed before entry; report raw left-minus-right intervals."""
    left, right = np.asarray(left, dtype=float), np.asarray(right, dtype=float)
    if left.shape != right.shape or left.ndim != 1 or len(left) < 2:
        raise ValueError("At least two aligned seed pairs required")
    difference = left - right
    if not np.isfinite(difference).all():
        raise ValueError("Missing outcomes cannot be silently dropped")
    rng = np.random.default_rng(20261120)
    sampled = difference[rng.integers(0, len(left), size=(resamples, len(left)))].mean(axis=1)
    ci = np.quantile(sampled, [.025, .975]).tolist()
    observed = float(difference.mean())
    flips = rng.choice([-1., 1.], size=(permutations, len(left)))
    null = np.abs((flips * difference).mean(axis=1))
    p = float((np.count_nonzero(null >= abs(observed) - 1e-15) + 1) / (permutations + 1))
    benefit = difference if higher else -difference
    wins, ties, losses = (int(np.count_nonzero(benefit > 1e-12)),
                          int(np.count_nonzero(np.abs(benefit) <= 1e-12)),
                          int(np.count_nonzero(benefit < -1e-12)))
    from scipy.stats import beta
    n = len(left)
    win_ci = [float(beta.ppf(.025, wins, n - wins + 1)) if wins else 0.,
              float(beta.ppf(.975, wins + 1, n - wins)) if wins < n else 1.]
    return {"n": n, "mean_difference_left_minus_right": observed,
            "paired_CI95": ci, "permutation_p_two_sided": p,
            "wins": wins, "ties": ties, "losses": losses,
            "win_rate": wins / n, "win_rate_CI95_Clopper_Pearson": win_ci,
            "higher_is_better": higher}


def holm(values):
    order = np.argsort(values)
    adjusted = [None] * len(values)
    running = 0.
    for i, index in enumerate(order):
        running = max(running, (len(values) - i) * values[index])
        adjusted[int(index)] = min(1., float(running))
    return adjusted
