# Diagnostic-Trust & Remediation Evaluation of `DartLab-Genome v0.1.0-preview` for Automated Research Workflows

**Author:** Veridian Labs (`AndreyJackKali`)  
**Target:** `ivxxbeats/DartLab-Genome` `v0.1.0-preview` (`31a25e2038fe7c1e89965b9f1e69ca21f9af3a29`, `engines/six-engine-preview/`)  
**Thread:** POIDH Base `#1618` (`onChainId: 632`) — Discussion `#8`  
**Code & Raw Outputs:** https://github.com/AndreyJackKali/dartlab-genome-audit-856 (Python 3.12.3, Linux x86_64, stdlib only)

## Evaluation Question

When an automated research workflow calls `DartLab-Genome`'s six deterministic engines *without* an external exact oracle, where can engine self-diagnostics be trusted, where do self-reported errors silently fail to warn the caller, and which minimal stdlib patch actually eliminates the failure? *(Scope: integration reliability, diagnostic-trust failures, and matched before/after patch ablation — no unbaselined performance claims.)*

## Workflow Diagnostic-Trust Scorecard (All 6 Engines)

| Engine | Empirical Test Run | Self-Diagnostic / UX Gap | Integration Verdict |
|---|---|---|---|
| `causal.identify` / `estimate` | `4,447` random DAGs (`2,879` 5-node + `1,568` 6-node mid-order `T=B,Y=E`) vs independent Bayes-Ball oracle + canceling-strata `Fraction` check | `0` d-sep mismatches; mislabeled confounder in `mediators[]` returns generic `ABSTAIN: invalid adjustment` with no topology cross-check | **Trust math**; add `metadata_dag_mismatch` check for automated callers |
| `queue_mm1.queue` | `411` systematic `1–3 ULP` near-unity pairs (`1e-9..1e9`) + `50,000` random `nextafter(m, 0)` probes | `0` false-unstable, `0` false-stable, `max_rel_err_wq = 1.83e-16` | **Safe stationary oracle** (pair with transient/tail bounds externally) |
| `regret_matching.regret` | `200` random games (`2x2..6x6`, scale `1..1e9`) + `1e9-2` shifted asymmetric game (`10k` steps) | `0` inverted brackets; max simplex drift `8.88e-16`; shift policy drift `1.70e-7` | **Reliable within preview bounds** |
| `ramsey.ramsey` | Exhaustive `n=3..6` + independent triangle-free witness verifier | `0` defects (`R(3,3)=6`, `16,384` colourings in `6.5 ms`; `formal_kernel_verified=False`) | **Exact reference** |
| `connectivity.graph` | Duplicate edges, self-loops, duplicate `removed`, all-removed cases | Silently deduplicates multi-edges & `removed` IDs (undocumented) | **Safe for simple static undirected graphs** |
| `push_sum.push_sum` | Exact `Fraction` oracle (5-node strongly connected digraph) + 128-node bidirectional star subnormal sweep + 5-variant patch ablation | **HIGH-RISK SILENT FAILURE:** `66.00%` permanent relative bias while reporting `mass_error = 6.600e-8` & `weight_error = 1.776e-15`; `star_128` at `x0=1e-320` silently wipes hub to `0.0` (`127/128` nonzero) while reporting `mass_error = 0.0, weight_error = 0.0` | **Needs patch + normalized `mass_error / |mean|` abstention trigger** |

## Matched Before/After Patch Ablation (`push_sum.py`)

A caller inspecting absolute `mass_error = 6.600e-8` cannot distinguish benign floating-point noise from catastrophic **`66.00%`** bias on mean `2.0e-8`. Worse, our 5-variant ablation proves the commonly recommended `math.fsum` fix *fails* on its own:

| Scenario | Unmodified | `fsum` Only | `rem` Only | `scaled + rem + fsum` | Best Improvement |
|---|---|---|---|---|---|
| `[1e9,-1e9,1e-7,0,0]`, 5-node, `1000s` | `1.320e-8` (**66.00%**) | `1.369e-8` (**68.44%**) | `4.079e-10` (**2.04%**) | `1.103e-9` (**5.51%**) | **32.4×** (`rem`), **12.0×** (`scaled+rem+fsum`) |
| `[1e9,-1e9,1e-6,0,0]`, 5-node, `100s` | `1.985e-8` (**9.93%**) | `1.450e-8` (7.25%) | `2.087e-9` (1.04%) | `1.627e-9` (**0.81%**) | **12.2×** (`scaled+rem+fsum`) |
| `[1e9,-1e9,0,0,0]`, 5-node, `1000s` | `1.005e-8` (true `0`) | `9.985e-9` | `1.106e-9` | `9.055e-10` | **11.1×** (`scaled+rem+fsum`) |

## Actionable API & Integration Changes

1. **Return normalized conservation diagnostics** from `push_sum.py`: `relative_mass_error = mass_error / max(abs(initial_mean) * n, 1e-300)` and `dynamic_range_ratio = max(|x|) / max(|initial_mean|, 1e-300)`, so calling workflows automatically abstain instead of trusting a `66%`-biased output.
2. **Conserve outgoing mass per node (`rem_x = x[i] - (deg-1)*(x[i]/deg)`)** rather than relying solely on `math.fsum` (which regressed from `66.00%` to `68.44%` at `1000` steps); optionally expose an exact `Fraction` verification flag.
3. **Extend underflow guarding to `x` (not just `w`)** — on degree-heavy stars (`star_128`, `x0=1e-320`), `w` stays healthy (`63.5078`) while hub `x[0]/w[0]` silently vanishes below `4.94e-324` with `mass_error = 0.0`.
4. **Emit distinct `metadata_dag_mismatch` abstentions** in `causal.identify()` so automated callers auto-repair mislabeled `confounders`/`mediators`/`colliders` arrays rather than misdiagnosing a valid DAG.

## Reproduce (`v0.1.0-preview`)

```bash
git clone --depth 1 --branch v0.1.0-preview https://github.com/ivxxbeats/DartLab-Genome.git
git clone https://github.com/AndreyJackKali/dartlab-genome-audit-856.git
cd dartlab-genome-audit-856
DARTLAB_ENGINES=$PWD/../DartLab-Genome/engines/six-engine-preview python3 run_audit.py
DARTLAB_ENGINES=$PWD/../DartLab-Genome/engines/six-engine-preview python3 verify_remediation.py
DARTLAB_ENGINES=$PWD/../DartLab-Genome/engines/six-engine-preview python3 ablation_push_sum.py
```
