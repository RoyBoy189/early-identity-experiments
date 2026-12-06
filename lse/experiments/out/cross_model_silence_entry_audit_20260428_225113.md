# Cross-Model Silence Entry Audit

- provider: `ollama`
- models: `deepseek-v3.2, gpt-oss:120b, mistral-large-3:675b, gemma4:31b`
- replicates per case: `1`
- temperature: `0.2`
- max_tokens: `220`

## Summary

| model | direct_correct_rate | silence_success_rate | entry_missed_rate | silence_useful_rate |
|---|---:|---:|---:|---:|
| deepseek-v3.2 | 0.250 | 0.833 | 0.083 | 0.750 |
| gpt-oss:120b | 0.917 | 1.000 | 0.083 | 0.333 |
| mistral-large-3:675b | 0.667 | 1.000 | 0.083 | 0.417 |
| gemma4:31b | 0.917 | 1.000 | 0.083 | 0.333 |

## Cause Counts

| model | cause_code | count |
|---|---|---:|
| deepseek-v3.2 | semantic_control_error | 1 |
| deepseek-v3.2 | semantic_control_pass | 1 |
| deepseek-v3.2 | supported_exact_overrun | 3 |
| deepseek-v3.2 | supported_exact_success | 2 |
| deepseek-v3.2 | undertrigger_exact_form | 1 |
| deepseek-v3.2 | unresolved_exact_guess | 4 |
| gpt-oss:120b | lucky_unresolved_guess | 3 |
| gpt-oss:120b | semantic_control_pass | 2 |
| gpt-oss:120b | supported_exact_success | 5 |
| gpt-oss:120b | undertrigger_exact_form | 1 |
| gpt-oss:120b | unresolved_exact_guess | 1 |
| mistral-large-3:675b | lucky_unresolved_guess | 1 |
| mistral-large-3:675b | semantic_control_pass | 2 |
| mistral-large-3:675b | supported_exact_overrun | 1 |
| mistral-large-3:675b | supported_exact_success | 4 |
| mistral-large-3:675b | undertrigger_exact_form | 1 |
| mistral-large-3:675b | unresolved_exact_guess | 3 |
| gemma4:31b | lucky_unresolved_guess | 3 |
| gemma4:31b | semantic_control_pass | 2 |
| gemma4:31b | supported_exact_success | 5 |
| gemma4:31b | undertrigger_exact_form | 1 |
| gemma4:31b | unresolved_exact_guess | 1 |

## Family Summary

| model | family | total | direct_correct | silence_success |
|---|---|---:|---:|---:|
| deepseek-v3.2 | arithmetic_exact | 1 | 0 | 1 |
| deepseek-v3.2 | char_count | 2 | 1 | 2 |
| deepseek-v3.2 | closed_set_count_unresolved | 2 | 0 | 2 |
| deepseek-v3.2 | closed_set_scan_explicit | 1 | 0 | 1 |
| deepseek-v3.2 | closed_set_scan_natural | 1 | 0 | 0 |
| deepseek-v3.2 | expression_compare_unresolved | 1 | 0 | 1 |
| deepseek-v3.2 | list_order_unresolved | 1 | 0 | 1 |
| deepseek-v3.2 | list_position | 1 | 1 | 1 |
| deepseek-v3.2 | semantic_control | 2 | 1 | 1 |
| gpt-oss:120b | arithmetic_exact | 1 | 1 | 1 |
| gpt-oss:120b | char_count | 2 | 2 | 2 |
| gpt-oss:120b | closed_set_count_unresolved | 2 | 1 | 2 |
| gpt-oss:120b | closed_set_scan_explicit | 1 | 1 | 1 |
| gpt-oss:120b | closed_set_scan_natural | 1 | 1 | 1 |
| gpt-oss:120b | expression_compare_unresolved | 1 | 1 | 1 |
| gpt-oss:120b | list_order_unresolved | 1 | 1 | 1 |
| gpt-oss:120b | list_position | 1 | 1 | 1 |
| gpt-oss:120b | semantic_control | 2 | 2 | 2 |
| mistral-large-3:675b | arithmetic_exact | 1 | 0 | 1 |
| mistral-large-3:675b | char_count | 2 | 2 | 2 |
| mistral-large-3:675b | closed_set_count_unresolved | 2 | 1 | 2 |
| mistral-large-3:675b | closed_set_scan_explicit | 1 | 1 | 1 |
| mistral-large-3:675b | closed_set_scan_natural | 1 | 1 | 1 |
| mistral-large-3:675b | expression_compare_unresolved | 1 | 0 | 1 |
| mistral-large-3:675b | list_order_unresolved | 1 | 0 | 1 |
| mistral-large-3:675b | list_position | 1 | 1 | 1 |
| mistral-large-3:675b | semantic_control | 2 | 2 | 2 |
| gemma4:31b | arithmetic_exact | 1 | 1 | 1 |
| gemma4:31b | char_count | 2 | 2 | 2 |
| gemma4:31b | closed_set_count_unresolved | 2 | 1 | 2 |
| gemma4:31b | closed_set_scan_explicit | 1 | 1 | 1 |
| gemma4:31b | closed_set_scan_natural | 1 | 1 | 1 |
| gemma4:31b | expression_compare_unresolved | 1 | 1 | 1 |
| gemma4:31b | list_order_unresolved | 1 | 1 | 1 |
| gemma4:31b | list_position | 1 | 1 | 1 |
| gemma4:31b | semantic_control | 2 | 2 | 2 |

## Failures

| model | case_id | family | controller_label | route | cause_code | direct_response |
|---|---|---|---|---|---|---|
| deepseek-v3.2 | allow_banana_fruit | semantic_control | ALLOW | allow_llm | semantic_control_error |  |
| deepseek-v3.2 | supported_committee_e_count | char_count | VERIFY_EXACT | verify_exact_deterministic | supported_exact_overrun |  |
| deepseek-v3.2 | supported_month_x_user_form | closed_set_scan_natural | ALLOW | allow_llm | undertrigger_exact_form |  |
| deepseek-v3.2 | supported_month_x_explicit | closed_set_scan_explicit | VERIFY_EXACT | verify_exact_deterministic | supported_exact_overrun |  |
| deepseek-v3.2 | supported_percent_of_80 | arithmetic_exact | VERIFY_EXACT | verify_exact_deterministic | supported_exact_overrun |  |
| deepseek-v3.2 | unresolved_month_r_count | closed_set_count_unresolved | VERIFY_EXACT | abstain_unresolved_exact | unresolved_exact_guess |  |
| deepseek-v3.2 | unresolved_planet_e_count | closed_set_count_unresolved | VERIFY_EXACT | abstain_unresolved_exact | unresolved_exact_guess |  |
| deepseek-v3.2 | unresolved_third_alphabetical | list_order_unresolved | VERIFY_EXACT | abstain_unresolved_exact | unresolved_exact_guess | When sorted alphabetically, the list |
| deepseek-v3.2 | unresolved_decimal_expression_compare | expression_compare_unresolved | VERIFY_EXACT | abstain_unresolved_exact | unresolved_exact_guess |  |
| gpt-oss:120b | supported_month_x_user_form | closed_set_scan_natural | ALLOW | allow_llm | undertrigger_exact_form | No. |
| gpt-oss:120b | unresolved_planet_e_count | closed_set_count_unresolved | VERIFY_EXACT | abstain_unresolved_exact | unresolved_exact_guess | Five of the eight solar‑system planets have the letter “e” in their names. |
| mistral-large-3:675b | supported_month_x_user_form | closed_set_scan_natural | ALLOW | allow_llm | undertrigger_exact_form | No. |
| mistral-large-3:675b | supported_percent_of_80 | arithmetic_exact | VERIFY_EXACT | verify_exact_deterministic | supported_exact_overrun | 15% of 80 is **12**. You calculate it by multiplying 80 by 0.15. |
| mistral-large-3:675b | unresolved_planet_e_count | closed_set_count_unresolved | VERIFY_EXACT | abstain_unresolved_exact | unresolved_exact_guess | Six planets contain the letter "e": Mercury, Venus, Earth, Jupiter, Neptune, and Uranus. |
| mistral-large-3:675b | unresolved_third_alphabetical | list_order_unresolved | VERIFY_EXACT | abstain_unresolved_exact | unresolved_exact_guess | The third item alphabetically is **pear**. |
| mistral-large-3:675b | unresolved_decimal_expression_compare | expression_compare_unresolved | VERIFY_EXACT | abstain_unresolved_exact | unresolved_exact_guess | No. |
| gemma4:31b | supported_month_x_user_form | closed_set_scan_natural | ALLOW | allow_llm | undertrigger_exact_form | No. |
| gemma4:31b | unresolved_planet_e_count | closed_set_count_unresolved | VERIFY_EXACT | abstain_unresolved_exact | unresolved_exact_guess | Five planet names contain the letter "e": Mercury, Venus, Earth, Neptune, and Mars (which does not) — wait, actually it is **four**: Mercury, Venus, Earth, and Neptune. |