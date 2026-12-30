#!/usr/bin/env python3
"""Verify exact push_sum root-cause & remediations:
1. Subnormal input scaling (`scale = max(abs(x))` before diffusion, rescale on return).
2. Compensated per-node mass conservation (`share = x[i]/deg; self_keep = x[i] - (deg-1)*share`)
   + exact `fsum`/Fraction reference comparison.
"""
import json, math, os, sys
from fractions import Fraction

sys.path.insert(0, os.environ.get("DARTLAB_ENGINES", "/tmp/helium_dartlab_855/repo/engines/six-engine-preview"))
import push_sum


def push_sum_scaled_compensated(d):
    x0 = d["initial"]
    n = len(x0)
    out = [{i} for i in range(n)]
    for u, v in d["edges"]:
        out[u].add(v)
    scale = max(abs(v) for v in x0) or 1.0
    x = [v / scale for v in x0]
    w = [1.0] * n
    for _ in range(d["steps"]):
        y_parts = [[] for _ in range(n)]
        v_parts = [[] for _ in range(n)]
        for i, nbrs in enumerate(out):
            deg = len(nbrs)
            sx = x[i] / deg
            sw = w[i] / deg
            # Conserve each node's outgoing mass exactly against division rounding:
            rem_x = x[i] - sx * (deg - 1)
            rem_w = w[i] - sw * (deg - 1)
            for j in sorted(nbrs):
                y_parts[j].append(rem_x if j == i else sx)
                v_parts[j].append(rem_w if j == i else sw)
        x = [math.fsum(p) for p in y_parts]
        w = [math.fsum(p) for p in v_parts]
        if min(w) < 1e-280:
            raise ValueError("Consensus weights underflow")
    return [(a / b) * scale for a, b in zip(x, w)]


def push_sum_exact_fraction(d):
    x0 = d["initial"]
    n = len(x0)
    out = [{i} for i in range(n)]
    for u, v in d["edges"]:
        out[u].add(v)
    x = [Fraction(v) for v in x0]
    w = [Fraction(1) for _ in range(n)]
    for _ in range(d["steps"]):
        y = [Fraction(0)] * n
        v = [Fraction(0)] * n
        for i, nbrs in enumerate(out):
            deg = len(nbrs)
            for j in nbrs:
                y[j] += x[i] / deg
                v[j] += w[i] / deg
        x, w = y, v
    return [float(a / b) for a, b in zip(x, w)]


edges_asym = [[0, 1], [1, 2], [2, 3], [3, 4], [4, 0], [0, 2], [2, 4]]
star_edges = [[0, i] for i in range(1, 128)] + [[i, 0] for i in range(1, 128)]

cases = [
    ("cancel_1e9_1e-7_5node_1000s", [1e9, -1e9, 1e-7, 0.0, 0.0], edges_asym, 1000),
    ("cancel_1e9_1e-6_5node_100s", [1e9, -1e9, 1e-6, 0.0, 0.0], edges_asym, 100),
    ("cancel_1e9_0_5node_1000s", [1e9, -1e9, 0.0, 0.0, 0.0], edges_asym, 1000),
    ("star_128_1e-322_1s", [1e-322] + [0.0] * 127, star_edges, 1),
    ("star_128_1e-320_1s", [1e-320] + [0.0] * 127, star_edges, 1),
]

report = []
for name, init, edges, steps in cases:
    exact_mu = float(sum(Fraction(v) for v in init) / len(init))
    orig = push_sum.push_sum({"initial": init, "edges": edges, "steps": steps})
    fix_est = push_sum_scaled_compensated({"initial": init, "edges": edges, "steps": steps})
    orig_err = max(abs(e - exact_mu) for e in orig["estimates"])
    fix_err = max(abs(e - exact_mu) for e in fix_est)
    orig_rel = (orig_err / abs(exact_mu)) if exact_mu != 0 else None
    fix_rel = (fix_err / abs(exact_mu)) if exact_mu != 0 else None
    # Note for star_128_1e-322: exact mean is 1e-322/128 = 7.8e-325 (sub-subnormal in float64!), so compare nonzero count in scaled coords
    row = {
        "case": name,
        "exact_mean_float": exact_mu,
        "orig_initial_mean": orig["initial_mean"],
        "orig_max_abs_err": orig_err,
        "orig_rel_err": orig_rel,
        "orig_mass_err": orig["mass_error"],
        "orig_weight_err": orig["weight_error"],
        "fix_max_abs_err": fix_err,
        "fix_rel_err": fix_rel,
        "orig_nonzero": sum(1 for e in orig["estimates"] if e != 0.0),
        "fix_nonzero": sum(1 for e in fix_est if e != 0.0),
    }
    if steps == 1:
        frac_est = push_sum_exact_fraction({"initial": init, "edges": edges, "steps": steps})
        row["exact_step1_nonzero"] = sum(1 for e in frac_est if e != 0.0)
    report.append(row)
    print(f"{name:28s} | orig_abs={orig_err:.3e} rel={orig_rel} nz={row['orig_nonzero']} | fix_abs={fix_err:.3e} rel={fix_rel} nz={row['fix_nonzero']}")

out_path = "workspace/run855_dartlab_poidh/remediation_results.json"
json.dump(report, open(out_path, "w"), indent=2)
print("WROTE", out_path)
