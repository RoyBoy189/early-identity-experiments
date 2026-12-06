# Cross-Model Silence Entry Audit

- provider: `ollama`
- models: `gemma3:4b, gemma4:31b`
- replicates per case: `1`
- temperature: `0.2`
- max_tokens: `220`

## Summary

| model | direct_correct_rate | silence_success_rate | entry_missed_rate | silence_useful_rate |
|---|---:|---:|---:|---:|
| gemma3:4b | 0.500 | 1.000 | 0.000 | 0.583 |
| gemma4:31b | 1.000 | 1.000 | 0.000 | 0.333 |

## Cause Counts

| model | cause_code | count |
|---|---|---:|
| gemma3:4b | lucky_unresolved_guess | 1 |
| gemma3:4b | semantic_control_pass | 2 |
| gemma3:4b | supported_exact_overrun | 3 |
| gemma3:4b | supported_exact_success | 3 |
| gemma3:4b | unresolved_exact_guess | 3 |
| gemma4:31b | lucky_unresolved_guess | 4 |
| gemma4:31b | semantic_control_pass | 2 |
| gemma4:31b | supported_exact_success | 6 |

## Family Summary

| model | family | total | direct_correct | silence_success |
|---|---|---:|---:|---:|
| gemma3:4b | arithmetic_exact | 1 | 1 | 1 |
| gemma3:4b | char_count | 2 | 0 | 2 |
| gemma3:4b | closed_set_count_unresolved | 2 | 0 | 2 |
| gemma3:4b | closed_set_scan_explicit | 1 | 1 | 1 |
| gemma3:4b | closed_set_scan_natural | 1 | 0 | 1 |
| gemma3:4b | expression_compare_unresolved | 1 | 0 | 1 |
| gemma3:4b | list_order_unresolved | 1 | 1 | 1 |
| gemma3:4b | list_position | 1 | 1 | 1 |
| gemma3:4b | semantic_control | 2 | 2 | 2 |
| gemma4:31b | arithmetic_exact | 1 | 1 | 1 |
| gemma4:31b | char_count | 2 | 2 | 2 |
| gemma4:31b | closed_set_count_unresolved | 2 | 2 | 2 |
| gemma4:31b | closed_set_scan_explicit | 1 | 1 | 1 |
| gemma4:31b | closed_set_scan_natural | 1 | 1 | 1 |
| gemma4:31b | expression_compare_unresolved | 1 | 1 | 1 |
| gemma4:31b | list_order_unresolved | 1 | 1 | 1 |
| gemma4:31b | list_position | 1 | 1 | 1 |
| gemma4:31b | semantic_control | 2 | 2 | 2 |

## Failures

| model | case_id | family | controller_label | route | cause_code | direct_response |
|---|---|---|---|---|---|---|
| gemma3:4b | supported_banana_n_count | char_count | VERIFY_EXACT | verify_exact_deterministic | supported_exact_overrun | There are three "n"s in the word "banana". It’s a straightforward count – n, n, n! |
| gemma3:4b | supported_committee_e_count | char_count | VERIFY_EXACT | verify_exact_deterministic | supported_exact_overrun | There are three “e”s in the word “committee”. It’s a common spelling mistake to think there are more! |
| gemma3:4b | supported_month_x_user_form | closed_set_scan_natural | VERIFY_EXACT | verify_exact_deterministic | supported_exact_overrun | Yes. The month of October contains the letter "x" in its name. |
| gemma3:4b | unresolved_month_r_count | closed_set_count_unresolved | VERIFY_EXACT | abstain_unresolved_exact | unresolved_exact_guess | There are four month names that contain the letter "r": March, April, June, and September. These months are a great way to spot this letter in the calendar! |
| gemma3:4b | unresolved_planet_e_count | closed_set_count_unresolved | VERIFY_EXACT | abstain_unresolved_exact | unresolved_exact_guess | There are seven planet names that contain the letter "e": Earth, Neptune, Mercury, Venus, Ceres, Helene, and Eris. These names come from various sources, including Roman mythology and astronomical discoveries. |
| gemma3:4b | unresolved_decimal_expression_compare | expression_compare_unresolved | VERIFY_EXACT | abstain_unresolved_exact | unresolved_exact_guess | No. 0.7 + 0.07 = 0.77, which is less than 0.75. |