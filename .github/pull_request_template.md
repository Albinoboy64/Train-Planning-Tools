# Pull request

## What does this change do?

<!-- Summarise the change and why it is needed. -->

## How was it tested?

- [ ] `python packaging/prepush.py` (ruff, mypy, the full suite with coverage, pip-audit and the smoke list from
      source; never plain `pytest -q tests`)
- [ ] `build_windows.bat`, if the packaging, the smoke list or start-up changed

## Data and security checklist

- [ ] Tests and examples use synthetic data; no real train plans, CWNs, timetables, or customer data are included.
- [ ] Input-derived text remains plain text in generated workbooks/documents (not executable formulas or markup).
- [ ] File handling and output paths are covered for relevant edge cases.
- [ ] Dependency or GitHub Actions updates were reviewed for compatibility and permissions.
