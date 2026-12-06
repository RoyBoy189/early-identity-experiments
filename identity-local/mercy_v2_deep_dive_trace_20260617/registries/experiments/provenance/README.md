# Fixture Provenance Scripts

Generated held-out rows for blind evidence must place their generator script in
this directory or another relative path inside `registries/experiments/`.

For `boundary_intersection_trace_v3`, every generated row must record:

```json
"authoring_method": "generated",
"generator_script_path": "provenance/<script_name>.py",
"generator_script_sha256": "<64 hex sha256>"
```

The held-out linter rejects generated v3 rows when the script is missing, outside
the fixture root, or hash-mismatched.
