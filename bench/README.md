# Forma Benchmarks & Verification Suite

Independent geometric verification, LLM benchmark harnesses, and archived evaluation logs for Forma.

## Requirements

- Python 3.10+ with `trimesh`, `scipy`, `numpy`, `tiktoken` (and `matplotlib` for chart generation).
- Compiled Forma binaries (`cargo build --release`).
- Optional: local Blender executable for `bpy` comparison / `.blend` import checks. Set `BLENDER_BIN=/path/to/blender` if `blender` is not on `PATH`.
- Optional: `OPENROUTER_API_KEY` for running LLM evaluation matrices (`eval_baseline.py`, `eval_ablation.py`, `eval_matrix.py`).

## Key Scripts

| Script | Purpose |
|---|---|
| `verify.py` | Independent mesh verifier (`trimesh` + `scipy` Chamfer, Hausdorff-99, Generalized Winding Number IoU, watertight/non-manifold checks, 16-layer slicing, Blender import check). |
| `tasks.py` | Canonical 12-task exact-dimension benchmark definitions and Blender reference generators (`ref_meshes/*.glb`). |
| `gate_verify.py` | End-to-end automated verification gate across all 12 canonical geometries, MCP token budget, binary footprint, and fuzz suite. |
| `verify_tier1_parity.py` | Parity checks for deformers, curves, LSCM UV packing, QEM decimation, and Surface Nets remeshing against Blender. |
| `eval_baseline.py` / `eval_ablation.py` / `eval_matrix.py` | Multi-model LLM evaluation harnesses (`bpy` vs `Forma-Pipe` / `Forma-DSL`). |

Run scripts directly from the repository root (e.g. `python3 bench/gate_verify.py`).

## Executing model output

`eval_mcp_ax.py` denies shell fallback by default and rejects tool calls that were
not advertised for the trial. `--no-bailout-probe` remains an explicit opt-out.
Use `--allow-bailout-bash` only inside a disposable isolated environment: it grants
model responses host shell access. A temporary working directory and timeout are
not a sandbox. Keep personal files, production credentials and unrestricted
network access out of that environment. The Blender comparison harnesses also
execute model-generated Python and require the same isolation.

Run the local security regressions without an API key:

```bash
python3 -m unittest discover -s tests -p test_security_helpers.py
cargo test --locked -p forma-lang --test security_limits
```

## Archived Optimization Scripts & Results

- `results/` stores the raw JSON/JSONL trial logs referenced by [`docs/EXTENDED_BENCHMARK_REPORT.md`](../docs/EXTENDED_BENCHMARK_REPORT.md) and the archived reports in `docs/`.
- `colab_autoresearch.py`, `colab_autoresearch_w2.py`, `colab_autoresearch_w3.py`, and [`notebooks/forma_autoresearch_colab.ipynb`](../notebooks/forma_autoresearch_colab.ipynb) are **historical optimization scripts** written against earlier intermediate commits (their embedded source patches have already been integrated into `crates/forma-core` and are not intended to be re-applied on `main`).
