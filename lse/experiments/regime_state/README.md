# Regime-State Conditioning Experiment

This folder tests a replacement for C5:

- `baseline_factored`: factored feedback, no local conditioning
- `c5_local_conditioning`: factored feedback, local upstream conditioning
- `regime_state`: factored feedback, graph-aware state index

## Run

- `python e:\LSE\experiments\regime_state\regime_state_experiment.py`
- `python e:\LSE\experiments\regime_state\regime_state_audit.py`
- `python e:\LSE\experiments\regime_state\residue_signal_experiment.py`
- `python e:\LSE\experiments\regime_state\residue_signal_audit.py`
- `python e:\LSE\experiments\regime_state\flow_signal_experiment.py`
- `python e:\LSE\experiments\regime_state\flow_signal_audit.py`
- `python e:\LSE\experiments\regime_state\flow_dual_mode_experiment.py`
- `python e:\LSE\experiments\regime_state\flow_dual_mode_audit.py`
- `python e:\LSE\experiments\regime_state\nonlocal_head_lite_experiment.py`
- `python e:\LSE\experiments\regime_state\nonlocal_head_lite_audit.py`
- `python e:\LSE\experiments\regime_state\contextual_bandit_lite_experiment.py`
- `python e:\LSE\experiments\regime_state\contextual_bandit_lite_audit.py`
- `python e:\LSE\experiments\regime_state\qtable_communication_signal_scan.py`

## Outputs

- `regime_state_results.json`
- `regime_state_audit_results.json`
- `residue_signal_results.json`
- `residue_signal_audit_results.json`
- `flow_signal_results.json`
- `flow_signal_audit_results.json`
- `flow_dual_mode_results.json`
- `flow_dual_mode_audit_results.json`
- `nonlocal_head_lite_results.json`
- `nonlocal_head_lite_results_replication.json`
- `nonlocal_head_lite_audit_results.json`
- `contextual_bandit_lite_results.json`
- `contextual_bandit_lite_results_replication.json`
- `contextual_bandit_lite_audit_results.json`
- `qtable_communication_scan_results.json`
