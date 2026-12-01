# nf-core module patches: prevalence and fragility

Pilot study of how nf-core pipelines patch shared modules with `nf-core modules patch`, and how often
those patches stop applying when the module changes upstream.

nf-core pipelines are built from a shared library of modules ([nf-core/modules](https://github.com/nf-core/modules)).
When a pipeline needs a module to behave differently, it can keep a local `.diff` patch that nf-core tools
re-applies on every `nf-core modules update`. If upstream changes the same lines, the patch fails and has
to be redone by hand. This repository measures how common such patches are and how quickly they break.

## Pilot results

Snapshot of 22 November 2026: release branches of all 147 active nf-core pipelines and nf-core/modules at
[`46842d1`](https://github.com/nf-core/modules/commit/46842d1ee933d20b78619d513aef7713ed121d72).

| | |
|---|---|
| Pipelines with at least one patched module | 57 of 130 (43.8%) |
| Patched module installations | 281 of 2,893 (9.7%) |
| Patches that fail on the next upstream change to their module | 62 of 231 (26.8%) |
| Patches that no longer apply to the current upstream version | 137 of 231 (59.3%) |
| Broken patches that apply again on a later version | 0 of 137 |
| Inconsistent patch records (stale, out of sync, or file missing) | 45 of 281 (16.0%) |
| Modules patched independently by two or more pipelines | 36 (2 identical fixes) |

Patched modules are **not** further behind upstream than unpatched ones (median 4 vs 5 upstream changes;
Wilcoxon p = 0.97 within pipelines).

![Share of patches still applying after k upstream changes](results/survival.png)

## Repository layout

```
notebooks/
  01_modules.ipynb    parse modules.json of every pipeline
  02_replay.ipynb     apply each patch to every later version of its module
  03_lag.ipynb        how far behind upstream patched vs unpatched modules are
  04_copatch.ipynb    compare patches on the same module across pipelines
  patchlib.py         shared helpers (git access, patch application, diff parsing)
scripts/
  fetch_data.py       downloads the pinned snapshot into data/
  pipelines.lock      exact commit of every pipeline used
results/              csv outputs and figure for the snapshot above
```

## Reproducing the results

Requirements: Python 3.10+, git, and GNU `patch`. On Windows, `patch` ships with Git for Windows
(`C:\Program Files\Git\usr\bin`).

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt

python scripts/fetch_data.py       # ~3 GB, a few minutes
```

The download should finish with `fetched 147 of 147 pipelines, 138 have modules.json`. Re-running the script
only retries pipelines that failed.

Then run the notebooks in order from the `notebooks/` folder (`jupyter lab`). Notebook 02 takes roughly
3 to 10 minutes; the others run in seconds to a couple of minutes. On Windows, add Git's tools to the PATH
in the same terminal first:

```powershell
$env:Path += ";C:\Program Files\Git\usr\bin"
```

Because every pipeline and nf-core/modules are pinned to fixed commits, a fresh run reproduces the numbers above.

## Method notes

- A patch is replayed against the module at the commit the pipeline installed (`git_sha` in `modules.json`)
  and at every later commit of nf-core/modules that modified that module.
- Patches are applied with nf-core tools' own `ComponentsDiffer.try_apply_patch` (nf-core tools 4.2.2), the
  routine used by `nf-core modules update`. GNU `patch --fuzz=0` is run as a cross-check and agrees on 97.7%
  of the 1,881 attempts.
- Patches that do not apply to their own base version are reported as inconsistent records and excluded from
  the fragility figures.

## Limitations

- A single snapshot of release branches; the history of patches (creation, re-creation, removal) is not yet analysed.
- "Fails" means the diff no longer applies as text. It does not imply that a pipeline would produce wrong results,
  and a patch that applies cleanly is not guaranteed to be correct.

## Contact

[Hasan Mahmud Shanto], [mahmudshanto619@gmail.com]