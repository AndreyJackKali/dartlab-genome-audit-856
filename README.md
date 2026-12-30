# DartLab Genome `v0.1.0-preview` — Six-Engine Audit, Ablation & Integration Study

Deterministic, Python stdlib-only audit and ablation harness targeting `ivxxbeats/DartLab-Genome` tag `v0.1.0-preview` (commit `31a25e2038fe7c1e89965b9f1e69ca21f9af3a29`).

## Engine SHA-256 Checksums (`v0.1.0-preview`)

- `push_sum.py`: `1db48f98867196b4a06b88eddbe13304253e36007993b9267b3d4257e3f9b3f0`
- `causal.py`: `d854169ed8d7c5bbf63a3ed2dfdba8340973c77857abf65518656fdf8e415197`
- `queue_mm1.py`: `256990b922d652127838d79b98d0bab56ea82835dc93fdc53d0cd5650232e0fc`
- `regret_matching.py`: `9b524cadaf796bfb3c9f306426b9f63a6dfa6e8636b0c7a256b33c2088290465`
- `ramsey.py`: `36b28a056340738cce63f95f434a0d00bb076e596a3280bda3552eb6581cc488`
- `connectivity.py`: `3d5ed7aa6b630c657829f6d65555d081b695b74b577cfe8e554ccf0bd48e93ef`

## Key Results

1. **`push_sum.py` remediation ablation (5-node strongly connected asymmetric digraph, `[1e9, -1e9, 1e-7, 0, 0]`, `steps=1000`, exact mean `2.0e-8`):**
   - Unmodified engine: **`66.00%`** relative error (`1.320e-8`, `mass_error = 6.600e-8`, `weight_error = 1.776e-15`).
   - `math.fsum` alone (without self-remainder conservation): **`68.44%`** relative error (`1.369e-8`) — **worse** than baseline!
   - Self-remainder conservation alone (`rem_only`): **`2.04%`** relative error (`4.079e-10`) — **32.4x** smaller!
   - Scaled self-remainder + `math.fsum`: **`5.51%`** (`1.103e-9`, **12.0x** smaller); on `[1e9, -1e9, 1e-6, 0, 0]` (`steps=100`): **`9.93% -> 0.81%`** (**12.2x** smaller); on exact-zero-mean `[1e9, -1e9, 0, 0, 0]` (`steps=1000`): **`1.005e-8 -> 9.055e-10`** (**11.1x** smaller).
2. **`push_sum.py` asymmetric single-node subnormal hub wipeout (`star_128`, `steps=1`, `x0=1e-320`):**
   - Leaves retain nonzero estimates (`127/128` nonzero, `est[1] = 1.6e-322`), while **only hub node `0` silently drops to `0.0`** (`100%` error on node `0`) and the engine reports `mass_error = 0.0`, `weight_error = 0.0`.
3. **`causal.py` independent Bayes-Ball oracle:** `0 / 4,447` mismatches across 5-node (`2,879`) and 6-node mid-order `T=B, Y=E` (`1,568`) DAGs, plus a metadata-vs-DAG abstention blind spot (`mislabel_confounder_as_mediator`).
4. **Remaining engines confirmed clean:** `queue_mm1` (`411` systematic + `50,000` random near-unity probes, `0` misclassifications, max rel err `1.83e-16`), `regret_matching` (`200` random games, `0` inverted brackets, max simplex drift `8.88e-16`), `ramsey` (`n=3..6` exact, `R(3,3)=6`), `connectivity` (silent dedup/self-loop behavior documented).

## Reproduce

```bash
git clone --depth 1 --branch v0.1.0-preview https://github.com/ivxxbeats/DartLab-Genome.git
DARTLAB_ENGINES=$PWD/DartLab-Genome/engines/six-engine-preview python3 run_audit.py
DARTLAB_ENGINES=$PWD/DartLab-Genome/engines/six-engine-preview python3 verify_remediation.py
DARTLAB_ENGINES=$PWD/DartLab-Genome/engines/six-engine-preview python3 ablation_push_sum.py
```

## Reports

- `POIDH_1617_REPORT.md` — Bounty #001 (POIDH Base `#1617`, Discussion `#12`)
- `POIDH_1618_REPORT.md` — Bounty #002 (POIDH Base `#1618`, Discussion `#8`)
- `audit_results.json`, `remediation_results.json`, `ablation_results.json` — raw deterministic JSON outputs
