# Developer setup and validation

## Supported build environment

The supported release build uses Python 3.14.10 (with Tcl/Tk 9) as configured in `.github/workflows/build-windows.yml` and the exact package versions in `packaging/build-requirements.txt`. Those pins are the tested release-build environment; `requirements.txt` contains minimum versions for running from source.

## Run the app from source

```powershell
python -m pip install -r requirements.txt
python TrainPlanningTools.py
```

## Run the same checks as CI

Install the exact packages from `packaging/build-requirements.txt` in a clean environment (`pip install --require-hashes --no-deps -r packaging/build-requirements.txt`), then run:

```powershell
ruff check .
mypy
python -m pytest -q tests --cov --cov-report=term-missing
```

The coverage run fails under the floor set in `pyproject.toml`; raise the floor as coverage grows. The dependency audit uses its own pins:

```powershell
python -m pip install --require-hashes -r packaging/audit-requirements.txt
pip-audit --strict --disable-pip --require-hashes -r packaging/build-requirements.txt
```

CI (`.github/workflows/build-windows.yml`) runs these as separate jobs: **lint**, **typecheck**, **test** (with coverage) and **audit**. Only when all four pass does the **build** job make the portable executable, run the packaged-app smoke tests, make the CycloneDX SBOM and checksums and, for a new version, publish the release; the **promote** job then merges any other green branch (apart from Dependabot's, which go through a pull request) into `main`, checking the merge result again first when `main` has moved on. `.github/workflows/codeql.yml` runs CodeQL code scanning separately. `build_windows.bat` runs the same checks and smoke tests locally (Python 3.14 needed). For changes to packaging, CLI entry points, file readers, or output generation, add or check the smoke tests in both the workflow and `build_windows.bat` as well as the unit tests. Test data must be synthetic; do not commit real CWNs, XML exports, train prints, timetables, or other sensitive operational data.

## Repository settings for maintainers

`main` receives its changes from the **promote** job, which pushes the merge itself once a branch's build is green, so a rule that requires a pull request or a review before anything reaches `main` stops every release. Protect `main` only against force pushes and deletion (Branch protection rules or Rulesets); if more maintainers join and reviews are wanted, add the promote job's token (`AUTO_MERGE_TOKEN`, or GitHub Actions) to the rule's bypass list first. GitHub branch protection cannot be configured from repository files.

Keep Actions permissions least-privilege. The workflow's default is `contents: read`; only the jobs that need more ask for it themselves: `build` (`contents: write` to publish GitHub Releases, plus `id-token: write` and `attestations: write` for the build provenance attestation) and `promote` (`contents: write` to merge into `main`). The `lint`, `typecheck`, `test` and `audit` jobs only read the repository; if the build and the release are ever split into separate jobs, give `contents: write` to the release job only. The `build` job of `main` uses a concurrency group so two builds can never publish a version at the same time. Every action is pinned to a full commit SHA with its version in a comment (Dependabot updates both). `promote` has no concurrency group (a waiting run would be replaced and its branch never merged): it merges and checks again whenever `main` moves, and only its push step gets the token that can push. Releases carry `TrainPlanningTools.cdx.json` (SBOM) and `SHA256SUMS.txt`; a new runtime package must be pinned in the `# the app` section of `packaging/build-requirements.txt` so it appears in the SBOM (`tests/test_release.py` checks this).

## Dependency updates

Use a separate change for dependency updates. Every pin in `packaging/build-requirements.txt` and `packaging/audit-requirements.txt` carries the SHA-256 of each of its files on PyPI and is installed with `--require-hashes`: after changing a version, run `python packaging/pins.py hash` to refresh the hashes (it reads only PyPI's JSON API). Update the tested pins run the full Windows workflow, and only then consider changing the source-install minimums in `requirements.txt`. Dependabot (`.github/dependabot.yml`) proposes updates for the pinned packages and the GitHub Actions (minor and patch updates grouped; it leaves `requirements.txt` alone); its PRs for major Actions updates should be checked against the Windows runner and Node runtime requirements before merging, and a bumped package must pass the audit job.
