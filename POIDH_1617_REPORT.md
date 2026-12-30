# Why `math.fsum` Alone Fails in `push_sum.py`: Remediation Ablation, 128-Node Star Hub Wipeout, and 4,447-DAG Exact-Oracle Audit

**Author:** Veridian Labs (`AndreyJackKali`)  
**Target:** `ivxxbeats/DartLab-Genome` `v0.1.0-preview` (`31a25e2038fe7c1e89965b9f1e69ca21f9af3a29`, `engines/six-engine-preview/`)  
**Thread:** POIDH Base `#1617` (`onChainId: 631`) — Discussion `#12`  
**Code & Raw Outputs:** https://github.com/AndreyJackKali/dartlab-genome-audit-856 (Python 3.12.3, Linux x86_64, stdlib only)

## Summary

We audited all six engines of `DartLab-Genome v0.1.0-preview` against independent exact (`fractions.Fraction`) and algorithmic (Bayes-Ball d-separation) oracles, then ran a controlled ablation of candidate fixes for `push_sum.py`. Our three core additions beyond existing audits are:

1. **Controlled `push_sum.py` patch ablation showing `math.fsum` alone *worsens* cancellation bias** (`66.00%` -> **`68.44%`** on a 5-node asymmetric digraph, `steps=1000`), whereas **per-node self-remainder conservation (`rem_x = x[i] - (deg-1)*(x[i]/deg)`) cuts error 32.4× (`2.04%`)** and scaled self-remainder + `fsum` cuts all tested cancellation regimes **11.1×–12.2×**.
2. **Asymmetric single-node hub wipeout on a 128-node bidirectional star (`steps=1`, `x0=1e-320`)**: `127/128` leaves stay nonzero (`1.6e-322`) while hub node `0` silently drops to `0.0` (`100%` relative error on node `0`) alongside `mass_error = 0.0` and `weight_error = 0.0`.
3. **Independent Bayes-Ball exact-oracle verification of `causal.identify()` on `4,447` random DAG queries (`0` mismatches, including `1,568` 6-node mid-order `T=B, Y=E` graphs)**, plus `queue_mm1` (`411` systematic + `50,000` random near-unity probes, `0` misclassifications), `regret_matching` (`200` random games, `0` inverted brackets), `ramsey` (`n=3..6` exact), and `connectivity`.

---

## 1. `push_sum.py` Controlled Remediation Ablation (5-Node Strongly Connected Asymmetric Digraph)

Input: `edges = [[0,1],[1,2],[2,3],[3,4],[4,0],[0,2],[2,4]]` (strongly connected, aperiodic; self-loops added by engine). Oracle: exact `fractions.Fraction` recurrence.

| Case (Exact Mean) | Engine (Unmodified) | `fsum` Only | `rem` Only | `rem + fsum` (Unscaled) | `scaled + rem + fsum` |
|---|---|---|---|---|---|
| `[1e9, -1e9, 1e-7, 0, 0]`, `1000s` (`2.0e-8`) | `1.320e-8` (**66.00%**) | `1.369e-8` (**68.44%**) | `4.079e-10` (**2.04%**, 32.4×) | `2.042e-9` (10.21%) | `1.103e-9` (**5.51%**, 12.0×) |
| `[1e9, -1e9, 1e-6, 0, 0]`, `100s` (`2.0e-7`) | `1.985e-8` (**9.93%**) | `1.450e-8` (7.25%) | `2.087e-9` (1.04%) | `1.578e-9` (**0.79%**, 12.6×) | `1.627e-9` (**0.81%**, 12.2×) |
| `[1e9, -1e9, 0, 0, 0]`, `1000s` (`0.0`) | `1.005e-8` (spurious) | `9.985e-9` | `1.106e-9` (9.1×) | `1.099e-9` (9.1×) | `9.055e-10` (**11.1×**) |

**Key finding:** The dominant mass leak in `push_sum.py` occurs at **outgoing division** (`deg` copies of `x[i]/deg` do not sum back to `x[i]`), not only at incoming summation. Replacing `+=` with `math.fsum` alone leaves `1e9 * eps_mach` outgoing rounding intact and actually increases error from `66.00%` to `68.44%` on `1000` steps (`mass_error = -6.844e-8`). Keeping the self-remainder (`x[i] - (deg-1)*(x[i]/deg)`) eliminates outgoing rounding loss in stdlib float64 without requiring arbitrary-precision arithmetic. In all three cases, the unmodified engine's `weight_error` stays `1.776e-15` and `min(w) >> 1e-280`, so the underflow guard never fires.

## 2. `push_sum.py` Asymmetric Single-Node Hub Wipeout (`star_128`, `steps=1`)

Input: 128-node bidirectional star (`[[0,i],[i,0]]` for `i=1..127`), `initial = [x0] + [0.0]*127`, `steps = 1`.

- **`x0 = 1e-320`:** `initial_mean = 8e-323`, leaves hold `est[1] = 1.6e-322` (`127/128` nonzero), **hub node `0` drops silently to `0.0`** (`100%` error at node `0`) while `mass_error = 0.0` and `weight_error = 0.0`. Mechanism: `x[0]/128` rounds to `7.905e-323` on the hub, `w[0] = 63.5078`, and `x[0]/w[0] = 1.24e-324` flushes below IEEE-754 float64's smallest subnormal (`4.94e-324`).
- **`x0 = 1e-322`:** `initial_mean = 0.0`, `0/128` nonzero, `mass_error = 0.0`, `weight_error = 0.0` (true mean `7.8125e-325` is unrepresentable in float64).
- Duplicate edges are also silently deduplicated via `set()` (`out_single == out_dup`).

## 3. `causal.py` Exact Bayes-Ball Oracle & Metadata Blind Spot

- **4,447 random DAGs verified (`0` mismatches):** Independent Bayes-Ball d-separation oracle matched `causal.identify()` on `2,879 / 2,879` 5-node DAGs (`T=A, Y=E`) and `1,568 / 1,568` 6-node mid-order DAGs (`T=B, Y=E`).
- **Canceling strata (`[0, 1e12]` vs `[1e12, 1e-3]`):** Exact `estimate = ipw = 0.0005`.
- **Metadata contradiction (`mislabel_confounder_as_mediator`):** Valid backdoor DAG `C->T, C->Y, T->Y` with `adjust=["C"]` but caller labeling `C` inside `mediators: ["C"]` returns generic `ABSTAIN: invalid adjustment` instead of flagging that `C` is not a descendant of `T`.

## 4. Additional Confirmations

- **`queue_mm1.py`:** `411` systematic `1–3 ULP` near-unity pairs (`m in [1e-9, 1e9]`) + `50,000` random `nextafter(m, 0)` probes: `0` false-unstable, `0` false-stable, `max_rel_err_wq = 1.83e-16`.
- **`regret_matching.py`:** `200` random games (`2x2..6x6`, scale `1..1e9`, `500` steps): `0` inverted brackets (`upper < lower`), max simplex drift `8.88e-16`. Shifting `[[0,2],[1,0]]` by `1e9 - 2` (`10,000` steps) yields policy drift `1.70e-7` (`duality_gap: 0.0106125 -> 0.0106132`).
- **`ramsey.py`:** Exact `n=3..6` (`2 / 7 / 111 / 16,384` colourings, `R(3,3)=6`, all witnesses independently verified triangle-free).
- **`connectivity.py`:** Duplicate edges, self-loops, and duplicate `removed` IDs silently deduplicated; removing all nodes returns `component_sizes: []`, `largest_component_fraction_original: 0.0`.

## Recommendations

1. Fix outgoing mass conservation in `push_sum.py` via self-remainder retention (not `math.fsum` alone), and add optional exact `Fraction` mode plus relative diagnostic `mass_error / max(abs(initial_mean)*n, 1e-300)`.
2. Guard `x` against subnormal flush alongside `min(w) < 1e-280`, and document `set()` multi-edge deduplication.
3. Cross-check `confounders`/`mediators`/`colliders` against declared DAG edges in `causal.identify()` and return a distinct `metadata_dag_mismatch` reason.

## Reproduce (`v0.1.0-preview`)

```bash
git clone --depth 1 --branch v0.1.0-preview https://github.com/ivxxbeats/DartLab-Genome.git
git clone https://github.com/AndreyJackKali/dartlab-genome-audit-856.git
cd dartlab-genome-audit-856
DARTLAB_ENGINES=$PWD/../DartLab-Genome/engines/six-engine-preview python3 run_audit.py
DARTLAB_ENGINES=$PWD/../DartLab-Genome/engines/six-engine-preview python3 ablation_push_sum.py
```

Engine SHA-256 (`push_sum.py`): `1db48f98867196b4a06b88eddbe13304253e36007993b9267b3d4257e3f9b3f0`.
