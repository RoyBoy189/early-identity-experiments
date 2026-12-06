# Residue Validation

Validation run date: `2026-03-31`

## Command

```powershell
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD='1'
& C:/Users/roypo/miniconda3/envs/mercy311new/python.exe -m pytest test/test_residue_metrics.py test/test_residue_integration.py test/test_trace_standalone.py -q
```

Run directory:

```text
e:\LSE\Mercy\Mercyv3\MercyAndNarsv2
```

## Result

```text
.....                                                                    [100%]
5 passed, 2 warnings in 0.99s
```

## Warnings

1. `PytestCollectionWarning`
   - `test_trace_standalone.py` contains a helper class `TestResult` with a custom `__init__`, so pytest warns that it is not a test class
   - this is harmless for the intended test harness behavior

2. `PytestCacheWarning`
   - pytest could not create cache files under `E:\LSE\Mercy\Mercyv3\.pytest_cache`
   - tests still passed
   - this is an environment/permissions annoyance, not a residue logic failure

## Meaning Of This Validation

This validates the current narrow residue slice:

- core residue math helpers
- current Mercy integration hook
- standalone prototype/spec harness

It does **not** prove that the full `Residue.txt` plan is implemented. In particular, it does not prove:

- half-life is live in production
- feedback-loop adjustments are wired
- mode-geometry gap is live
- Claire gate weights are passed through the live integration path
