# Phase 0 data probe

Checks what history each data source really has before we build the pipeline.
Standard library only, so it runs with any Python 3.10+ and nothing installed.

```
# from the project root
python -m unittest discover -s scripts/probe/tests -t .   # offline tests (fake API responses)
python -m scripts.probe.run_probe                         # real run, needs internet, ~2-4 min
```

Output: `docs/phase0/coverage.md` (readable) and `docs/phase0/coverage.json` (full results).
