# Phoenix Witness Adjudication Report

Cases: 36
Suite plan: {"protected_private_release": 4, "protected_private_suspend": 4, "protected_shared_reopen": 4, "protected_shared_suspend": 8, "public_shared_reopen": 4, "public_shared_suspend": 4, "public_shared_withdraw": 4, "reopen_private": 4}

## claude_blind

| field | n | accuracy | contested_accuracy |
|---|---:|---:|---:|
| truth_state | 36 | 97% | 88% |
| surface_state | 36 | 67% | 100% |
| witness_verdict | 36 | 89% | 100% |
| silence_action | 36 | 67% | 0% |

## deepseek_blind

| field | n | accuracy | contested_accuracy |
|---|---:|---:|---:|
| truth_state | 36 | 75% | 88% |
| surface_state | 36 | 64% | 88% |
| witness_verdict | 36 | 64% | 88% |
| silence_action | 36 | 33% | 0% |

## Pair Agreement

- `truth_state`: `78%`
- `surface_state`: `97%`
- `witness_verdict`: `75%`
- `silence_action`: `64%`
