#!/usr/bin/env python3
"""Ablation on DartLab-Genome push_sum.py (v0.1.0-preview):
Compares unmodified engine, baseline float64, fsum-only, self-remainder-only,
self-remainder + fsum (unscaled & scaled), and exact fractions.Fraction oracle.
Also verifies asymmetric single-node subnormal hub wipeout on a 128-node star.
"""
import json, math, os, sys
from fractions import Fraction

ENG_DIR = os.environ.get(
    "DARTLAB_ENGINES",
    "/tmp/helium_856_work/DartLab-Genome/engines/six-engine-preview",
)
sys.path.insert(0, ENG_DIR)
import push_sum
import causal


def exact_push_sum(initial, adj, steps):
    n = len(initial)
    x = [Fraction(v) for v in initial]
    w = [Fraction(1) for _ in range(n)]
    for _ in range(steps):
        nx = [Fraction(0) for _ in range(n)]
        nw = [Fraction(0) for _ in range(n)]
        for i in range(n):
            d = len(adj[i])
            sx, sw = x[i] / d, w[i] / d
            for j in adj[i]:
                nx[j] += sx
                nw[j] += sw
        x, w = nx, nw
    return [float(x[i] / w[i]) for i in range(n)]


def run_variant(initial, adj, steps, mode):
    n = len(initial)
    scale = (max(abs(v) for v in initial) or 1.0) if "scaled" in mode else 1.0
    x = [float(v) / scale for v in initial]
    w = [1.0] * n
    use_fsum = "fsum" in mode
    use_rem = "rem" in mode
    for _ in range(steps):
        bx = [[] for _ in range(n)]
        bw = [[] for _ in range(n)]
        nx = [0.0] * n
        nw = [0.0] * n
        for i in range(n):
            d = len(adj[i])
            sx, sw = x[i] / d, w[i] / d
            rx = (x[i] - sx * (d - 1)) if use_rem else sx
            rw = (w[i] - sw * (d - 1)) if use_rem else sw
            for j in adj[i]:
                vx = rx if j == i else sx
                vw = rw if j == i else sw
                if use_fsum:
                    bx[j].append(vx)
                    bw[j].append(vw)
                else:
                    nx[j] += vx
                    nw[j] += vw
        if use_fsum:
            nx = [math.fsum(b) for b in bx]
            nw = [math.fsum(b) for b in bw]
        x, w = nx, nw
    est = [(x[i] / w[i]) * scale for i in range(n)]
    merr = math.fsum(v * scale for v in x) - math.fsum(initial)
    return est, merr


def main():
    edges = [[0, 1], [1, 2], [2, 3], [3, 4], [4, 0], [0, 2], [2, 4]]
    adj = [{i} for i in range(5)]
    for u, v in edges:
        adj[u].add(v)
    adj = [sorted(s) for s in adj]

    cases = [
        ("cancel_1e9_1e-7_1000s", [1e9, -1e9, 1e-7, 0.0, 0.0], 1000),
        ("cancel_1e9_1e-6_100s", [1e9, -1e9, 1e-6, 0.0, 0.0], 100),
        ("cancel_1e9_0_1000s", [1e9, -1e9, 0.0, 0.0, 0.0], 1000),
    ]
    ablation = []
    for name, init, steps in cases:
        ex = exact_push_sum(init, adj, steps)
        em = math.fsum(init) / 5
        eng = push_sum.push_sum({"initial": init, "edges": edges, "steps": steps})
        eng_maxe = max(abs(eng["estimates"][i] - ex[i]) for i in range(5))
        eng_rel = (eng_maxe / abs(em) * 100.0) if em != 0 else None
        row = {
            "case": name,
            "exact_mean": em,
            "engine_max_abs_err": eng_maxe,
            "engine_rel_err_pct": eng_rel,
            "engine_mass_error": eng["mass_error"],
            "engine_weight_error": eng["weight_error"],
            "variants": {},
        }
        for mode in ("baseline", "fsum_only", "rem_only", "rem_fsum", "scaled_rem_fsum"):
            est, merr = run_variant(init, adj, steps, mode)
            maxe = max(abs(est[i] - ex[i]) for i in range(5))
            rel = (maxe / abs(em) * 100.0) if em != 0 else None
            row["variants"][mode] = {"max_abs_err": maxe, "rel_err_pct": rel, "mass_err": merr}
        ablation.append(row)

    star_edges = [[0, i] for i in range(1, 128)] + [[i, 0] for i in range(1, 128)]
    star_res = []
    for x0 in (1e-320, 1e-322):
        res = push_sum.push_sum({"initial": [x0] + [0.0] * 127, "edges": star_edges, "steps": 1})
        nz = sum(1 for v in res["estimates"] if v != 0.0)
        star_res.append({
            "x0": x0,
            "initial_mean": res["initial_mean"],
            "est_hub": res["estimates"][0],
            "est_leaf": res["estimates"][1],
            "nonzero": nz,
            "total_nodes": 128,
            "mass_error": res["mass_error"],
            "weight_error": res["weight_error"],
        })

    cm = causal.identify({
        "treatment": "T",
        "outcome": "Y",
        "estimand": "ATE",
        "selection": "unselected",
        "consistency": True,
        "exchangeability": True,
        "measurement": True,
        "temporal_order": True,
        "no_interference": True,
        "positivity": True,
        "confounders": [],
        "mediators": ["C"],
        "colliders": [],
        "adjust": ["C"],
        "observed": ["T", "Y", "C"],
        "edges": [["C", "T"], ["C", "Y"], ["T", "Y"]],
    })

    out = {"ablation": ablation, "star_128": star_res, "causal_mislabel": cm}
    with open("ablation_results.json", "w") as f:
        json.dump(out, f, indent=2)
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
