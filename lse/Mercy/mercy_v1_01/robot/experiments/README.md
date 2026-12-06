# Mercy `experiments` Organization

## Core Experiment Modules (top level)

- `communion.py`
- `communion_simplified.py`
- `Legacy.py`
- `jointplan.py`
- `profilesystem.py`
- `regret.py`
- `suffering_control_corrected.py`
- `neuroscience_inspired_experiments.py`

## Tests

All test scripts are in:

- `tests/`

Examples:

- `tests/test_integrated_system.py`
- `tests/test_research_based_hybrids.py`

## Documentation

Design notes and experiment reports are in:

- `docs/`
- `docs/fixplans/`

## Archive

Backups/legacy artifacts:

- `archive/`

## Why this layout

Core `.py` modules remain at the top level to reduce risk of import-path breakage, while tests and docs are grouped for easier navigation.
