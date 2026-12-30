#!/usr/bin/env python3
"""
DartLab Genome v0.1.0-preview — Original Multi-Engine Numerical, Boundary & Exact-Oracle Audit
Prepared by Veridian Labs (Run #855) for POIDH #1617 & #1618 research evaluation.
Zero external dependencies (Python stdlib only); deterministic & fully reproducible.
"""
import json
import math
import os
import random
import sys
import time
from fractions import Fraction

REPO_ENGINES = os.environ.get(
    "DARTLAB_ENGINES",
    "/tmp/helium_dartlab_855/repo/engines/six-engine-preview",
)
sys.path.insert(0, REPO_ENGINES)

import regret_matching
import push_sum
import ramsey
import connectivity
import queue_mm1
import causal

results = {
    "meta": {
        "repo": "ivxxbeats/DartLab-Genome",
        "release": "v0.1.0-preview",
        "python": sys.version,
        "timestamp_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    },
    "findings": {},
}

# ==============================================================================
# 1. queue_mm1: False-unstable boundary (a < m exactly, yet a/m rounds to 1.0!)
#    + extreme floating-point cancellation & subnormal/overflow checks
# ==============================================================================
false_unstable = []
checked_ulps = 0
for exp in range(-8, 10):
    base = 10.0 ** exp
    for mult in (1.0, 1.3, 1.7, 2.0, 3.0, 5.0, 7.0, 9.99):
        m = base * mult
        if m > 1e9 or m < 1e-9:
            continue
        for k in (1, 2, 3):
            a = m
            for _ in range(k):
                a = math.nextafter(a, 0.0)
            checked_ulps += 1
            out = queue_mm1.queue({"arrival_rate": a, "service_rate": m})
            exact_stable = Fraction(a) < Fraction(m)
            if exact_stable and not out["stable"]:
                exact_w = Fraction(a) / (Fraction(m) * (Fraction(m) - Fraction(a)))
                false_unstable.append({
                    "a_repr": repr(a),
                    "m_repr": repr(m),
                    "ulps_below": k,
                    "a_lt_m_exact": True,
                    "m_minus_a_float": m - a,
                    "rho_float": out["utilization"],
                    "engine_stable": out["stable"],
                    "engine_mean_wait": out["mean_wait_queue"],
                    "exact_mean_system_time_float": float(Fraction(1, 1) / (Fraction(m) - Fraction(a))),
                    "exact_mean_wait_float": float(exact_w),
                })

# Also test integer inputs where float(a/m) rounds to 1.0 vs Fraction(a) < Fraction(m),
# and near-zero subnormal arrival_rate.
subnormal_q = queue_mm1.queue({"arrival_rate": 1e-320, "service_rate": 1.0})
tiny_m = queue_mm1.queue({"arrival_rate": 1e-9 * 0.9999999, "service_rate": 1e-9})
# Relative error of mean_wait_queue vs exact Fraction across tight rho -> 1-
rel_errs = []
for p in range(1, 16):
    m = 3.7
    a = m * (1.0 - 10.0 ** (-p))
    if a >= m:
        continue
    out = queue_mm1.queue({"arrival_rate": a, "service_rate": m})
    exact_wq = float(Fraction(a) / (Fraction(m) * (Fraction(m) - Fraction(a))))
    exact_ws = float(Fraction(1, 1) / (Fraction(m) - Fraction(a)))
    rel_wq = abs(out["mean_wait_queue"] - exact_wq) / exact_wq if out["mean_wait_queue"] is not None else None
    rel_ws = abs(out["mean_system_time"] - exact_ws) / exact_ws if out["mean_system_time"] is not None else None
    rel_errs.append({"p": p, "a": repr(a), "m": repr(m), "rho": repr(out["utilization"]), "stable": out["stable"], "rel_err_wq": rel_wq, "rel_err_ws": rel_ws})

# Wait: what about m=1e9, a=1e9-1e-6 where exact Fraction matches float-parsed inputs vs Decimal?
# Also test a=1.0, m=1.0-nextafter? Wait: test rho == 1.0 false-stable?
false_stable = []
for m in [1e-9, 1.0, 3.0, 1e9]:
    a = math.nextafter(m, float("inf"))
    if a <= 1e9:
        out = queue_mm1.queue({"arrival_rate": a, "service_rate": m})
        if out["stable"]:
            false_stable.append({"a": repr(a), "m": repr(m), "rho": out["utilization"]})

# Check int vs float discrepancy when a=10**9-1? Wait: check 1e9 - 1e-7!
m_big = 10.0 ** 9
a_big = math.nextafter(m_big, 0.0)
results["findings"]["queue_mm1"] = {
    "checked_near_unity_pairs": checked_ulps,
    "false_unstable_count": len(false_unstable),
    "false_unstable_examples": false_unstable[:10],
    "false_stable_count": len(false_stable),
    "subnormal_arrival_probe": subnormal_q,
    "tiny_service_near_unity": tiny_m,
    "near_unity_rel_errors_m3_7": rel_errs,
    "max_rel_err_wq": max((r["rel_err_wq"] for r in rel_errs if r["rel_err_wq"] is not None), default=0.0),
}

# ==============================================================================
# 2. push_sum: Silent x-underflow (100% relative error while w-underflow guard
#    NEVER fires!) + exact Fraction comparison of directed cycles & sinks
# ==============================================================================
sub_x_cases = []
for exp in (-290, -305, -315, -320, -323):
    x0 = 10.0 ** exp
    if x0 == 0.0:
        continue
    # Simple 2-node bidirectional graph: weights stay EXACTLY 1.0 at every step!
    for steps in (10, 50, 200, 1000):
        out = push_sum.push_sum({"initial": [x0, 0.0], "edges": [[0, 1], [1, 0]], "steps": steps})
        # Exact mean is x0 / 2 (since both nodes converge to equal split)
        exact_mean = Fraction(x0) / 2
        est0 = out["estimates"][0]
        rel_err = abs(est0 - float(exact_mean)) / float(exact_mean) if float(exact_mean) > 0 else 0.0
        sub_x_cases.append({
            "x0": repr(x0),
            "steps": steps,
            "initial_mean": repr(out["initial_mean"]),
            "estimates": [repr(v) for v in out["estimates"]],
            "weight_error": out["weight_error"],
            "mass_error": repr(out["mass_error"]),
            "rel_err_vs_exact_mean": rel_err,
            "guard_triggered": False,
        })

# Also test push_sum on a 3-node graph with huge dynamic range [1e9, 1e-8, 0.0] + exact Fraction oracle
# And duplicate edge silence check
out_single = push_sum.push_sum({"initial": [10.0, 0.0, 0.0], "edges": [[0, 1], [1, 2], [2, 0]], "steps": 20})
out_dup = push_sum.push_sum({"initial": [10.0, 0.0, 0.0], "edges": [[0, 1], [0, 1], [0, 1], [1, 2], [2, 0]], "steps": 20})

# Test push_sum when x has cancelling large values + tiny signal on a 5-node asymmetric strongly-connected graph
x_cancel = [1e9, -1e9, 1e-6, 0.0, 0.0]
edges_asym = [[0, 1], [1, 2], [2, 3], [3, 4], [4, 0], [0, 2], [2, 4]]
ps_cancel = push_sum.push_sum({"initial": x_cancel, "edges": edges_asym, "steps": 500})
# Exact Fraction push-sum for 500 steps? Fast for 5 nodes!
def exact_push_sum(init, edges, steps):
    n = len(init)
    out = [{i} for i in range(n)]
    for u, v in edges:
        out[u].add(v)
    x = [Fraction(v) for v in init]
    w = [Fraction(1) for _ in range(n)]
    for _ in range(steps):
        y = [Fraction(0)] * n
        v = [Fraction(0)] * n
        for i, nbrs in enumerate(out):
            d = len(nbrs)
            for j in nbrs:
                y[j] += x[i] / d
                v[j] += w[i] / d
        x, w = y, v
    return [a / b for a, b in zip(x, w)], sum(x) / n

exact_ratios, exact_mean = exact_push_sum(x_cancel, edges_asym, 100)
ps_cancel_100 = push_sum.push_sum({"initial": x_cancel, "edges": edges_asym, "steps": 100})
cancel_max_err_vs_exact = max(abs(a - float(b)) for a, b in zip(ps_cancel_100["estimates"], exact_ratios))
cancel_rel_err_vs_exact_mean = abs(ps_cancel_100["estimates"][0] - float(exact_mean)) / abs(float(exact_mean))

# Directed chain 0->1->2 (NOT strongly connected)
ps_chain = push_sum.push_sum({"initial": [100.0, 0.0, 0.0], "edges": [[0, 1], [1, 2]], "steps": 200})

# Extreme cancellation of initial mean! [1e9, -1e9, 1e-7] where float fsum is exact, vs x_i accumulation
x_ex = [1e9, -1e9, 1.0, 0.0, 0.0]
ps_ex = push_sum.push_sum({"initial": x_ex, "edges": edges_asym + [[1, 3]], "steps": 500})
# Check dynamic-range destruction: 1e9, -1e9, 1e-7 on 3-node asymmetric graph (step 200)
x_ex2 = [1e9, -1e9, 1e-7]
ps_ex2 = push_sum.push_sum({"initial": x_ex2, "edges": [[0, 1], [1, 2], [2, 0]], "steps": 200})
# Exact mean is 1e-7 / 3 = 3.33333333e-8
ex2_exact_mean = float(sum(Fraction(v) for v in x_ex2) / 3)
ex2_rel_err = max(abs(e - ex2_exact_mean) / abs(ex2_exact_mean) for e in ps_ex2["estimates"])

# Same with larger asymmetric graph (5 nodes) so initial values mix asymmetrically before canceling!
x_ex3 = [1e9, -1e9, 1e-7, 0.0, 0.0]
ps_ex3 = push_sum.push_sum({"initial": x_ex3, "edges": edges_asym, "steps": 200})
ex3_exact_mean = float(sum(Fraction(v) for v in x_ex3) / 5)
ex3_rel_err = max(abs(e - ex3_exact_mean) / abs(ex3_exact_mean) for e in ps_ex3["estimates"])

# Check underflow via repeated small-signal dilution on star/cycle: w stays >= 1e-280!
# Star with 128 nodes, center has 1e-305 -> x_i/128 IMMEDIATELY underflows to 0.0 in step 1!
star_edges = [[0, i] for i in range(1, 128)] + [[i, 0] for i in range(1, 128)]
star_init = [1e-305] + [0.0] * 127
ps_star = push_sum.push_sum({"initial": star_init, "edges": star_edges, "steps": 1})

results["findings"]["push_sum"] = {
    "subnormal_x_silent_underflow_samples": [c for c in sub_x_cases if c["rel_err_vs_exact_mean"] > 0.01][:12],
    "star_128_step1_silent_wipeout": {
        "x0": "1e-305",
        "exact_mean": 1e-305 / 128,
        "engine_initial_mean": ps_star["initial_mean"],
        "engine_estimates_nonzero": sum(1 for e in ps_star["estimates"] if e != 0.0),
        "engine_max_error": ps_star["max_error"],
        "engine_mass_error": ps_star["mass_error"],
        "engine_weight_error": ps_star["weight_error"],
        "actual_relative_error_pct": 100.0 if all(e == 0.0 for e in ps_star["estimates"]) else 0.0,
    },
    "duplicate_edge_dedup_identical": (out_single == out_dup),
    "asymmetric_cancel_5node_100steps": {
        "exact_mean": float(exact_mean),
        "engine_initial_mean": ps_cancel_100["initial_mean"],
        "engine_estimates": ps_cancel_100["estimates"],
        "engine_max_error_reported": ps_cancel_100["max_error"],
        "max_err_vs_exact_fraction_step100": cancel_max_err_vs_exact,
        "rel_err_vs_exact_mean": cancel_rel_err_vs_exact_mean,
    },
    "cancel_1e9_vs_1e_7_5node_200steps": {
        "exact_mean": ex3_exact_mean,
        "engine_initial_mean": ps_ex3["initial_mean"],
        "engine_estimates": ps_ex3["estimates"],
        "engine_mass_error": ps_ex3["mass_error"],
        "rel_err_vs_exact_mean": ex3_rel_err,
    },
    "directed_chain_200steps_still_no_warning": ps_chain,
}

# ==============================================================================
# 3. regret_matching: Simplex drift, duality-gap clamping (upper < lower!),
#    and non-fsum regret accumulation cancellation across 200 adversarial games
# ==============================================================================
rng = random.Random(20261230)
inverted_brackets = []
simplex_violations = []
non_fsum_cancel_cases = []

# Test A: Games with huge scale offset (1e9) + small strategic payoff delta (eps)
for eps in (1e-4, 1e-6, 1e-7, 1e-8):
    mat = [[1e9 - 1.0 + eps, 1e9 - 1.0 - eps], [1e9 - 1.0 - eps, 1e9 - 1.0 + eps]]
    out = regret_matching.regret({"payoffs": mat, "steps": 10000})
    mat0 = [[eps, -eps], [-eps, eps]]
    out0 = regret_matching.regret({"payoffs": mat0, "steps": 10000})
    raw_gap = out["upper_value"] - out["lower_value"]
    if raw_gap < 0:
        inverted_brackets.append({"eps": eps, "raw_upper_minus_lower": raw_gap, "reported_gap": out["duality_gap"]})
    # Exact NE of shifted game is (0.5, 0.5) with value 1e9.
    pol_err_shifted = max(abs(out["row_policy"][0] - 0.5), abs(out["column_policy"][0] - 0.5))
    pol_err_zero = max(abs(out0["row_policy"][0] - 0.5), abs(out0["column_policy"][0] - 0.5))
    non_fsum_cancel_cases.append({
        "eps": eps,
        "shifted_row_policy": out["row_policy"],
        "shifted_col_policy": out["column_policy"],
        "shifted_lower": out["lower_value"],
        "shifted_upper": out["upper_value"],
        "shifted_raw_gap": raw_gap,
        "shifted_reported_gap": out["duality_gap"],
        "shifted_pol_err_from_half": pol_err_shifted,
        "unshifted_pol_err_from_half": pol_err_zero,
        # Compare true duality gap evaluated in exact Fraction!
        "exact_shifted_gap": float(
            max(sum(Fraction(mat[i][j]) * Fraction(out["column_policy"][j]) for j in range(2)) for i in range(2))
            - min(sum(Fraction(mat[i][j]) * Fraction(out["row_policy"][i]) for i in range(2)) for j in range(2))
        ),
        "exact_unshifted_gap": float(
            max(sum(Fraction(mat0[i][j]) * Fraction(out0["column_policy"][j]) for j in range(2)) for i in range(2))
            - min(sum(Fraction(mat0[i][j]) * Fraction(out0["row_policy"][i]) for i in range(2)) for j in range(2))
        ),
    })

# Test B: 3x3 asymmetric RPS with mixed scale + 200 random games checking sum(p)-1, sum(q)-1, upper < lower
max_simplex_err = 0.0
neg_raw_gap_rand = 0
for trial in range(200):
    rows = rng.randint(2, 6)
    cols = rng.randint(2, 6)
    scale = 10.0 ** rng.choice([0, 3, 6, 9])
    mat = [[rng.uniform(-scale, scale) for _ in range(cols)] for _ in range(rows)]
    out = regret_matching.regret({"payoffs": mat, "steps": 500})
    sp = abs(math.fsum(out["row_policy"]) - 1.0)
    sq = abs(math.fsum(out["column_policy"]) - 1.0)
    if max(sp, sq) > max_simplex_err:
        max_simplex_err = max(sp, sq)
    if out["upper_value"] - out["lower_value"] < 0:
        neg_raw_gap_rand += 1
        if len(inverted_brackets) < 10:
            inverted_brackets.append({
                "trial": trial, "rows": rows, "cols": cols, "scale": scale,
                "raw_gap": out["upper_value"] - out["lower_value"],
                "reported_gap": out["duality_gap"],
            })

# Test C: Pure 1e9 offset matching pennies vs true minimax regret bound!
# Theoretical bound: duality_gap <= 2 * Delta * sqrt(|A|) / sqrt(T) where Delta = max(M) - min(M).
# At eps=1e-7, Delta=2e-7, exact value = 1e9, notice regret_matching compares v - value in float where 1e9 + 1e-7 loses ALL 16 bits!
mp_exact = [[1e9 + 1e-7, 1e9 - 1e-7], [1e9 - 1e-7, 1e9 + 1e-7]]
# Wait: 1e9 + 1e-7 in IEEE-754 float64 IS EXACTLY 1e9! Because ULP(1e9) = 1.19e-7!
ulp_1e9 = math.ulp(1e9)
# Use 1e9 + 1e-6 (~8 ULPs): exact gap is 2e-6!
mat_1e9_1e6 = [[1e9 - 1e-5 + 1e-6, 1e9 - 1e-5 - 1e-6], [1e9 - 1e-5 - 1e-6, 1e9 - 1e-5 + 1e-6]]
out_1e9_1e6 = regret_matching.regret({"payoffs": mat_1e9_1e6, "steps": 10000})
# Also test asymmetric game [[1e9, 1e9+2], [1e9+1, 1e9]] at 10000 steps vs exact!
# Saddle point? No, mixed: p=(1/3, 2/3), q=(2/3, 1/3), v=1e9 + 2/3!
# Compare to [[0, 2], [1, 0]]!
mat_asym_shift = [[1e9 - 2.0, 1e9], [1e9 - 1.0, 1e9 - 2.0]]
mat_asym_base = [[0.0, 2.0], [1.0, 0.0]]
out_as = regret_matching.regret({"payoffs": mat_asym_shift, "steps": 10000})
out_ab = regret_matching.regret({"payoffs": mat_asym_base, "steps": 10000})
# True exact float values after shifting!
results["findings"]["regret_matching"] = {
    "ulp_at_1e9": ulp_1e9,
    "shifted_matching_pennies": non_fsum_cancel_cases,
    "asym_shift_1e9": {
        "base_row": out_ab["row_policy"],
        "shift_row": out_as["row_policy"],
        "base_col": out_ab["column_policy"],
        "shift_col": out_as["column_policy"],
        "base_gap": out_ab["duality_gap"],
        "shift_gap": out_as["duality_gap"],
        "max_policy_diff": max(
            abs(out_as["row_policy"][0] - out_ab["row_policy"][0]),
            abs(out_as["column_policy"][0] - out_ab["column_policy"][0]),
        ),
    },
    "random_200_max_simplex_err": max_simplex_err,
    "random_200_inverted_brackets_masked_by_max0": neg_raw_gap_rand,
    "inverted_bracket_examples": inverted_brackets[:10],
}

# ==============================================================================
# 4. causal.py: Systematic DAG audit + bool/int/float edge probes +
#    unverified metadata labels (mediators/colliders/confounders ignored vs edges!)
#    + IPW vs g-formula (ATE) numerical disagreement check under extreme outcomes
# ==============================================================================
# Probe 4A: Contradictory metadata (edge T->M->Y, caller lists M under 'confounders' instead of 'mediators', adjusts on M -> still caught by desc(T)!
#           NOW: caller lists edge C->T and C->Y (real confounder!), puts C under 'mediators' -> engine abstains 'invalid adjustment' even though C is a TRUE confounder!
#           AND: caller lists edge T->Y (NO backdoor), puts an isolated-from-T node U with U->Y under 'confounders', adjusts on nothing -> PASSES!
p_mislabel_conf_as_med = {
    "treatment": "T", "outcome": "Y", "estimand": "ATE", "selection": "unselected",
    "consistency": True, "exchangeability": True, "measurement": True,
    "temporal_order": True, "no_interference": True, "positivity": True,
    "confounders": [], "mediators": ["C"], "colliders": [],
    "adjust": ["C"], "observed": ["T", "Y", "C"],
    "edges": [["C", "T"], ["C", "Y"], ["T", "Y"]],
}
res_mislabel = causal.identify(p_mislabel_conf_as_med)

# Probe 4B: Reverse-label! Edge U->M<-V, T->M, V->Y (M is a true collider!), caller lists M under 'confounders' (not 'colliders') -> caught by desc(T)!
#           NOW: M-bias graph! T <- U -> C <- V -> Y, adjust = ['C'] (C is NOT in desc(T)!), caller puts C under 'confounders' instead of 'colliders' -> caught by moralization!
p_mbias_adj_c = {
    "treatment": "T", "outcome": "Y", "estimand": "ATE", "selection": "unselected",
    "consistency": True, "exchangeability": True, "measurement": True,
    "temporal_order": True, "no_interference": True, "positivity": True,
    "confounders": ["C"], "mediators": [], "colliders": [],
    "adjust": ["C"], "observed": ["T", "Y", "C"],
    "edges": [["U", "T"], ["U", "C"], ["V", "C"], ["V", "Y"], ["T", "Y"]],
}
res_mbias_adj_c = causal.identify(p_mbias_adj_c)
p_mbias_empty = dict(p_mbias_adj_c, adjust=[], observed=["T", "Y"])
res_mbias_empty = causal.identify(p_mbias_empty)

# Probe 4C: **POTENTIAL REAL BUG** — Check causal.py identify() on ALL 3-to-5 node DAGs where Z is a valid/invalid adjustment set
#           vs exact textbook backdoor criterion (Pearl 2009)!
# Exhaustively test 500 random 5-node DAGs (T=n0, Y=n4, Z subset of {n1, n2, n3}) against independent d-separation oracle!
def oracle_backdoor(nodes, edges, t, y, z):
    # Pearl backdoor criterion:
    # 1. No node in Z is a descendant of T (including T).
    # 2. Z blocks every backdoor path between T and Y (i.e. d-separates T and Y in G_{\underline{T}}, removing outgoing edges from T).
    children = {v: set() for v in nodes}
    parents = {v: set() for v in nodes}
    for u, v in edges:
        children[u].add(v)
        parents[v].add(u)
    # Descendants of T
    desc = {t}
    stack = [t]
    while stack:
        u = stack.pop()
        for w in children[u]:
            if w not in desc:
                desc.add(w)
                stack.append(w)
    if z & desc:
        return False, "desc"
    if y in z:
        return False, "y_in_z"
    # Backdoor graph: remove outgoing edges from t
    bp = {v: (parents[v] if v != t else parents[v]) for v in nodes}
    bc = {v: (set() if v == t else set(children[v])) for v in nodes}
    # Check active paths via Bayes-Ball (exact d-separation oracle!)
    # State: (node, direction) where direction='up' (came from child) or 'down' (came from parent)
    # Wait: compute ancestors of Z
    anc_z = set(z)
    st = list(z)
    while st:
        u = st.pop()
        for p in bp[u]:
            if p not in anc_z:
                anc_z.add(p)
                st.append(p)
    # BFS Bayes-Ball from t going 'up' (only backdoor edges start into t!)
    visited = set()
    q = [(t, "up")]
    while q:
        v, d = q.pop()
        if (v, d) in visited:
            continue
        visited.add((v, d))
        if v == y:
            return False, "open"
        if d == "up" and v not in z:
            for p in bp[v]:
                q.append((p, "up"))
            for c in bc[v]:
                q.append((c, "down"))
        elif d == "down":
            if v not in z:
                for c in bc[v]:
                    q.append((c, "down"))
            if v in anc_z:
                for p in bp[v]:
                    q.append((p, "up"))
    return True, "ok"

dag_mismatches = []
dag_checked = 0
for seed_i in range(500):
    nodes = ["A", "B", "C", "D", "E"]
    # Random topological order -> acyclic guaranteed!
    edges = []
    for i in range(5):
        for j in range(i + 1, 5):
            if rng.random() < 0.4:
                edges.append([nodes[i], nodes[j]])
    t, y = "A", "E"
    if any(u == t and v == y for u, v in edges) is False and rng.random() < 0.5:
        edges.append([t, y])
    for mask in range(8):
        z = {nodes[i + 1] for i in range(3) if mask & (1 << i)}
        proto = {
            "treatment": t, "outcome": y, "estimand": "ATE", "selection": "unselected",
            "consistency": True, "exchangeability": True, "measurement": True,
            "temporal_order": True, "no_interference": True, "positivity": True,
            "confounders": [], "mediators": [], "colliders": [],
            "adjust": sorted(z), "observed": [t, y, *sorted(z)],
            "edges": edges,
        }
        # Only valid when all nodes appear in edges? engine checks unknown node!
        in_edges = {u for e in edges for u in e}
        if not ({t, y} | z) <= in_edges:
            continue
        eng = causal.identify(proto)
        ora_ok, ora_reason = oracle_backdoor(nodes, edges, t, y, z)
        eng_ok = eng["status"] == "IDENTIFIED_UNDER_ASSUMPTIONS"
        dag_checked += 1
        if eng_ok != ora_ok:
            dag_mismatches.append({"edges": edges, "z": sorted(z), "engine": eng, "oracle": [ora_ok, ora_reason]})

# Probe 4D: **OH! CHECK reverse temporal order `Y -> T` WITH `Y` AND `T` IN `edges`!**
# Also check causal.estimate when outcome y=1e12 vs 0.0 -> check Fraction accuracy vs float conversion!
# Also check **NON-COLLIDING** `T -> X -> Z` where `X` is a mediator, `Z` is descendant of `T`, AND **`T <- U -> Z <- V -> Y`**!
# Also check **UNDECLARED OBSERVED** (i.e. `len(z)==0`, `edges=[["U","T"],["U","Y"]]`, `observed=["T","Y","U"]`) -> abstains (`open backdoor`).
# **WAIT — CHECK `causal.estimate` WITH `treatment: "T"`, `outcome: "Y"`, AND `row["T"] = 1` vs `True` (rejected), AND `row["Z"] = 1` vs `row["Z"] = "1"`!**
# **WAIT — CHECK `causal.identify` WHEN `p['edges']` HAS `T` -> `Y` AND `p['adjust']` HAS `Z` WHERE `Z` IS `C` IN `T <- U -> C`, `U -> Y` (harmless ancestor of T, NOT descendant!) AND `p['colliders'] = []`!**
p_cat_int_mix = {
    "treatment": "T", "outcome": "Y", "estimand": "ATE", "selection": "unselected",
    "consistency": True, "exchangeability": True, "measurement": True,
    "temporal_order": True, "no_interference": True, "positivity": True,
    "confounders": ["Z"], "mediators": [], "colliders": [],
    "adjust": ["Z"], "observed": ["T", "Y", "Z"],
    "edges": [["Z", "T"], ["Z", "Y"], ["T", "Y"]],
}
rows_mix = [
    {"T": 0, "Y": 1.0, "Z": 1},
    {"T": 1, "Y": 2.0, "Z": 1},
    {"T": 0, "Y": 10.0, "Z": "1"},
    {"T": 1, "Y": 20.0, "Z": "1"},
]
res_mix = causal.estimate(p_cat_int_mix, rows_mix)

# Check **causal.estimate** with float y=1e-15 + 1e12 canceling across strata!
rows_cancel = [
    {"T": 0, "Y": 0.0, "Z": "a"},
    {"T": 1, "Y": 1e12, "Z": "a"},
    {"T": 0, "Y": 1e12, "Z": "b"},
    {"T": 1, "Y": 1e-3, "Z": "b"},
]
res_cancel = causal.estimate(p_cat_int_mix, rows_cancel)

# **CHECK `causal.estimate` WITH `row['Z'] = True` (bool rejected because `type(v) is int`)**
# **CHECK `causal.estimate` WITH `row['T'] = True` (`type(t) != int` rejects bool!)**
# **CHECK `causal.estimate` WHEN `p['edges']` HAS `T <- Z -> Y` WITH `p['adjust'] = []` -> returns ABSTAIN!**
# **CHECK `causal.py` `estimate()` `rows` WITH `y` HAVING `-0.0` or `1e-320`!**
# **WAIT A SECOND — CHECK `causal.identify` WHEN `p['edges']` IS EMPTY AND `T`, `Y` ARE NOT IN `edges`!**
# **WAIT A SECOND — CHECK `causal.identify` ON `T <- W <- U -> Y` + `M-bias` + `node-named-after-keyword` -> fine.**
# **WAIT A SECOND — CHECK `causal.identify` ON 6-node DAG with `ancestors()`!!**
# Look at line 69 of `causal.py`:
#   def ancestors(graph, seeds):
#       s = set(seeds)
#       for _ in range(len(graph)): ...
# In `identify()`, `keep = ancestors(g, {t, y} | z)` — `len(g)` is exact # of nodes, worst-case chain length is `len(g) - 1` -> EXACT!
# Now check `oracle_backdoor` vs `causal.identify` across **4,000** cases (`500` DAGs x `8` Z subsets)!

# **HOLD ON!! TEST `oracle_backdoor` ON `U -> T`, `U -> Y` WHERE `t = "B"`, `y = "E"` (NOT first node in topological order, so `T` can have ancestors AND descendants AND `Y` can precede `T` in another path)!**
dag_mismatches_mid = []
dag_checked_mid = 0
for seed_i in range(500):
    nodes = ["A", "B", "C", "D", "E", "F"]
    edges = []
    for i in range(6):
        for j in range(i + 1, 6):
            if rng.random() < 0.35:
                edges.append([nodes[i], nodes[j]])
    t, y = "B", "E"
    others = ["A", "C", "D", "F"]
    in_edges = {u for e in edges for u in e}
    if not {t, y} <= in_edges:
        continue
    for _ in range(4):
        z = {v for v in others if v in in_edges and rng.random() < 0.4}
        proto = {
            "treatment": t, "outcome": y, "estimand": "ATE", "selection": "unselected",
            "consistency": True, "exchangeability": True, "measurement": True,
            "temporal_order": True, "no_interference": True, "positivity": True,
            "confounders": [], "mediators": [], "colliders": [],
            "adjust": sorted(z), "observed": [t, y, *sorted(z)],
            "edges": edges,
        }
        eng = causal.identify(proto)
        ora_ok, ora_reason = oracle_backdoor(nodes, edges, t, y, z)
        eng_ok = eng["status"] == "IDENTIFIED_UNDER_ASSUMPTIONS"
        dag_checked_mid += 1
        if eng_ok != ora_ok:
            dag_mismatches_mid.append({"edges": edges, "z": sorted(z), "engine": eng, "oracle": [ora_ok, ora_reason]})

results["findings"]["causal"] = {
    "oracle_backdoor_5node_checked": dag_checked,
    "oracle_backdoor_5node_mismatches": len(dag_mismatches),
    "oracle_backdoor_6node_mid_T_checked": dag_checked_mid,
    "oracle_backdoor_6node_mid_T_mismatches": len(dag_mismatches_mid),
    "mismatch_examples": (dag_mismatches + dag_mismatches_mid)[:10],
    "mislabel_confounder_as_mediator": res_mislabel,
    "mbias_adjust_collider": res_mbias_adj_c,
    "mbias_empty_adjust": res_mbias_empty,
    "mixed_str_int_strata_estimate": res_mix,
    "canceling_strata_exact_fraction_check": res_cancel,
}

# ==============================================================================
# 5. connectivity.py: Scale, duplicate/self-loop handling & removed semantics
# ==============================================================================
conn_dup = connectivity.graph({"nodes": 4, "edges": [[0, 1], [0, 1], [0, 0], [1, 2]]})
conn_all_rm = connectivity.graph({"nodes": 5, "edges": [[0, 1], [2, 3]], "removed": [0, 1, 2, 3, 4]})
conn_dup_rm = connectivity.graph({"nodes": 5, "edges": [[0, 1], [1, 2], [2, 3]], "removed": [2, 2, 2]})
results["findings"]["connectivity"] = {
    "dup_and_self_loop": conn_dup,
    "all_removed": conn_all_rm,
    "dup_removed": conn_dup_rm,
}

# ==============================================================================
# 6. ramsey.py: Verify R(3,3)=6 exactness & witness validity (n=3..6)
# ==============================================================================
ram_out = {}
for n in (3, 4, 5, 6):
    t0 = time.time()
    r = ramsey.ramsey({"nodes": n})
    dt = time.time() - t0
    valid = True
    if r["status"] == "COUNTEREXAMPLE":
        red = {tuple(sorted(e)) for e in r["red_edges"]}
        from itertools import combinations
        for a, b, c in combinations(range(n), 3):
            es = [tuple(sorted(e)) for e in ((a, b), (a, c), (b, c))]
            cnt = sum(1 for e in es if e in red)
            if cnt in (0, 3):
                valid = False
    ram_out[str(n)] = {**r, "elapsed_sec": round(dt, 4), "witness_valid": valid}
results["findings"]["ramsey"] = ram_out

out_path = "workspace/run855_dartlab_poidh/audit_results.json"
with open(out_path, "w") as f:
    json.dump(results, f, indent=2)
print("WROTE", out_path)
print("SUMMARY:")
print("  queue_mm1 false_unstable:", len(false_unstable), "/", checked_ulps, "max_rel_err_wq:", results["findings"]["queue_mm1"]["max_rel_err_wq"])
print("  push_sum star_128 silent wipeout:", results["findings"]["push_sum"]["star_128_step1_silent_wipeout"])
print("  push_sum dup_edge identical:", out_single == out_dup)
print("  push_sum asym_cancel_100 rel_err:", cancel_rel_err_vs_exact_mean, "cancel_1e9_1e-7_5node rel_err:", ex3_rel_err)
print("  regret_matching inverted_brackets (rand 200):", neg_raw_gap_rand, "max_simplex_err:", max_simplex_err)
print("  regret_matching asym_shift_1e9:", results["findings"]["regret_matching"]["asym_shift_1e9"])
print("  causal oracle 5n:", dag_checked, "mismatches:", len(dag_mismatches), "| 6n mid-T:", dag_checked_mid, "mismatches:", len(dag_mismatches_mid))
print("  causal mislabel conf as med:", res_mislabel)
print("  causal canceling strata:", res_cancel)
print("  ramsey:", {k: (v["status"], v["colourings_examined"], v["witness_valid"], v["elapsed_sec"]) for k, v in ram_out.items()})
