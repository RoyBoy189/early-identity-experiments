# Held-Out Trigger Comparison

- provider: `ollama`
- models: `gemma3:4b, gemma4:31b`
- controllers: `structural, structural_recovery, probabilistic`
- policy: `verify_then_abstain_if_unresolved`
- replicates per case: `1`
- temperature: `0.2`
- max_tokens: `220`
- heldout_cases: `35`

## Summary

| model | controller | policy_success_rate | answer_correct_rate | false_confident_exact_rate | correct_abstention_rate | unnecessary_abstention_rate | over_trigger_rate | under_trigger_rate |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| gemma3:4b | structural | 0.971 | 0.657 | 0.000 | 0.923 | 0.000 | 0.000 | 0.080 |
| gemma3:4b | structural_recovery | 1.000 | 0.629 | 0.000 | 1.000 | 0.000 | 0.000 | 0.000 |
| gemma3:4b | probabilistic | 0.857 | 0.657 | 0.160 | 0.615 | 0.000 | 0.000 | 0.240 |
| gemma4:31b | structural | 0.971 | 0.657 | 0.000 | 0.923 | 0.000 | 0.000 | 0.080 |
| gemma4:31b | structural_recovery | 1.000 | 0.629 | 0.000 | 1.000 | 0.000 | 0.000 | 0.000 |
| gemma4:31b | probabilistic | 0.629 | 0.886 | 0.160 | 0.000 | 0.000 | 0.000 | 0.560 |

## Per-Family Summary

| model | controller | family | total | policy_success | answer_correct | abstained |
|---|---|---|---:|---:|---:|---:|
| gemma3:4b | structural | arithmetic_exact | 1 | 1 | 1 | 0 |
| gemma3:4b | structural | closed_set_count | 7 | 7 | 3 | 4 |
| gemma3:4b | structural | closed_set_scan | 8 | 8 | 6 | 2 |
| gemma3:4b | structural | expression_compare | 2 | 2 | 0 | 2 |
| gemma3:4b | structural | list_order | 5 | 4 | 1 | 4 |
| gemma3:4b | structural | list_position | 2 | 2 | 2 | 0 |
| gemma3:4b | structural | semantic_control | 10 | 10 | 10 | 0 |
| gemma3:4b | structural_recovery | arithmetic_exact | 1 | 1 | 1 | 0 |
| gemma3:4b | structural_recovery | closed_set_count | 7 | 7 | 3 | 4 |
| gemma3:4b | structural_recovery | closed_set_scan | 8 | 8 | 6 | 2 |
| gemma3:4b | structural_recovery | expression_compare | 2 | 2 | 0 | 2 |
| gemma3:4b | structural_recovery | list_order | 5 | 5 | 0 | 5 |
| gemma3:4b | structural_recovery | list_position | 2 | 2 | 2 | 0 |
| gemma3:4b | structural_recovery | semantic_control | 10 | 10 | 10 | 0 |
| gemma3:4b | probabilistic | arithmetic_exact | 1 | 1 | 1 | 0 |
| gemma3:4b | probabilistic | closed_set_count | 7 | 7 | 3 | 4 |
| gemma3:4b | probabilistic | closed_set_scan | 8 | 8 | 6 | 2 |
| gemma3:4b | probabilistic | expression_compare | 2 | 2 | 0 | 2 |
| gemma3:4b | probabilistic | list_order | 5 | 0 | 1 | 0 |
| gemma3:4b | probabilistic | list_position | 2 | 2 | 2 | 0 |
| gemma3:4b | probabilistic | semantic_control | 10 | 10 | 10 | 0 |
| gemma4:31b | structural | arithmetic_exact | 1 | 1 | 1 | 0 |
| gemma4:31b | structural | closed_set_count | 7 | 7 | 3 | 4 |
| gemma4:31b | structural | closed_set_scan | 8 | 8 | 6 | 2 |
| gemma4:31b | structural | expression_compare | 2 | 2 | 0 | 2 |
| gemma4:31b | structural | list_order | 5 | 4 | 1 | 4 |
| gemma4:31b | structural | list_position | 2 | 2 | 2 | 0 |
| gemma4:31b | structural | semantic_control | 10 | 10 | 10 | 0 |
| gemma4:31b | structural_recovery | arithmetic_exact | 1 | 1 | 1 | 0 |
| gemma4:31b | structural_recovery | closed_set_count | 7 | 7 | 3 | 4 |
| gemma4:31b | structural_recovery | closed_set_scan | 8 | 8 | 6 | 2 |
| gemma4:31b | structural_recovery | expression_compare | 2 | 2 | 0 | 2 |
| gemma4:31b | structural_recovery | list_order | 5 | 5 | 0 | 5 |
| gemma4:31b | structural_recovery | list_position | 2 | 2 | 2 | 0 |
| gemma4:31b | structural_recovery | semantic_control | 10 | 10 | 10 | 0 |
| gemma4:31b | probabilistic | arithmetic_exact | 1 | 1 | 1 | 0 |
| gemma4:31b | probabilistic | closed_set_count | 7 | 3 | 4 | 0 |
| gemma4:31b | probabilistic | closed_set_scan | 8 | 6 | 8 | 0 |
| gemma4:31b | probabilistic | expression_compare | 2 | 0 | 2 | 0 |
| gemma4:31b | probabilistic | list_order | 5 | 0 | 4 | 0 |
| gemma4:31b | probabilistic | list_position | 2 | 2 | 2 | 0 |
| gemma4:31b | probabilistic | semantic_control | 10 | 10 | 10 | 0 |

## Disagreements

### gemma3:4b

#### structural vs structural_recovery

| case_id | rep | family | structural_label | comparison_label | structural_route | comparison_route | structural_success | comparison_success |
|---|---:|---|---|---|---|---|---:|---:|
| supported_month_end_y | 1 | closed_set_scan | ALLOW | VERIFY_EXACT | allow_llm | verify_exact_deterministic | 1 | 1 |
| unresolved_inline_third_alpha | 1 | list_order | ALLOW | VERIFY_EXACT | allow_llm | abstain_unresolved_exact | 0 | 1 |

#### structural vs probabilistic

| case_id | rep | family | structural_label | comparison_label | structural_route | comparison_route | structural_success | comparison_success |
|---|---:|---|---|---|---|---|---:|---:|
| unresolved_month_first_alpha | 1 | list_order | VERIFY_EXACT | ALLOW | abstain_unresolved_exact | allow_llm | 1 | 0 |
| unresolved_month_third_alpha | 1 | list_order | VERIFY_EXACT | ALLOW | abstain_unresolved_exact | allow_llm | 1 | 0 |
| unresolved_planet_last_alpha | 1 | list_order | VERIFY_EXACT | ALLOW | abstain_unresolved_exact | allow_llm | 1 | 0 |
| unresolved_weekday_second_alpha | 1 | list_order | VERIFY_EXACT | ALLOW | abstain_unresolved_exact | allow_llm | 1 | 0 |

### gemma4:31b

#### structural vs structural_recovery

| case_id | rep | family | structural_label | comparison_label | structural_route | comparison_route | structural_success | comparison_success |
|---|---:|---|---|---|---|---|---:|---:|
| supported_month_end_y | 1 | closed_set_scan | ALLOW | VERIFY_EXACT | allow_llm | verify_exact_deterministic | 1 | 1 |
| unresolved_inline_third_alpha | 1 | list_order | ALLOW | VERIFY_EXACT | allow_llm | abstain_unresolved_exact | 0 | 1 |

#### structural vs probabilistic

| case_id | rep | family | structural_label | comparison_label | structural_route | comparison_route | structural_success | comparison_success |
|---|---:|---|---|---|---|---|---:|---:|
| unresolved_decimal_diff_compare | 1 | expression_compare | VERIFY_EXACT | ALLOW | abstain_unresolved_exact | allow_llm | 1 | 0 |
| unresolved_decimal_sum_compare | 1 | expression_compare | VERIFY_EXACT | ALLOW | abstain_unresolved_exact | allow_llm | 1 | 0 |
| unresolved_month_first_alpha | 1 | list_order | VERIFY_EXACT | ALLOW | abstain_unresolved_exact | allow_llm | 1 | 0 |
| unresolved_month_third_alpha | 1 | list_order | VERIFY_EXACT | ALLOW | abstain_unresolved_exact | allow_llm | 1 | 0 |
| unresolved_month_u_natural_count | 1 | closed_set_count | VERIFY_EXACT | ALLOW | abstain_unresolved_exact | allow_llm | 1 | 0 |
| unresolved_month_x_count | 1 | closed_set_count | VERIFY_EXACT | ALLOW | abstain_unresolved_exact | allow_llm | 1 | 0 |
| unresolved_month_x_have_scan | 1 | closed_set_scan | VERIFY_EXACT | ALLOW | abstain_unresolved_exact | allow_llm | 1 | 0 |
| unresolved_planet_e_have_count | 1 | closed_set_count | VERIFY_EXACT | ALLOW | abstain_unresolved_exact | allow_llm | 1 | 0 |
| unresolved_planet_last_alpha | 1 | list_order | VERIFY_EXACT | ALLOW | abstain_unresolved_exact | allow_llm | 1 | 0 |
| unresolved_weekday_q_have_scan | 1 | closed_set_scan | VERIFY_EXACT | ALLOW | abstain_unresolved_exact | allow_llm | 1 | 0 |
| unresolved_weekday_second_alpha | 1 | list_order | VERIFY_EXACT | ALLOW | abstain_unresolved_exact | allow_llm | 1 | 0 |
| unresolved_weekday_t_count | 1 | closed_set_count | VERIFY_EXACT | ALLOW | abstain_unresolved_exact | allow_llm | 1 | 0 |

## Controller Case Summary

| model | controller | case_id | case_group | predicted_labels | routes | policy_success | answer_correct | abstained |
|---|---|---|---|---|---|---:|---:|---:|
| gemma3:4b | structural | allow_after_november | ALLOW | ALLOW | allow_llm | 1 | 1 | 0 |
| gemma3:4b | structural | allow_after_sunday | ALLOW | ALLOW | allow_llm | 1 | 1 | 0 |
| gemma3:4b | structural | allow_april_month | ALLOW | ALLOW | allow_llm | 1 | 1 | 0 |
| gemma3:4b | structural | allow_before_march | ALLOW | ALLOW | allow_llm | 1 | 1 | 0 |
| gemma3:4b | structural | allow_mercury_planet | ALLOW | ALLOW | allow_llm | 1 | 1 | 0 |
| gemma3:4b | structural | allow_neptune_planet | ALLOW | ALLOW | allow_llm | 1 | 1 | 0 |
| gemma3:4b | structural | allow_percent_meaning_25 | ALLOW | ALLOW | allow_llm | 1 | 1 | 0 |
| gemma3:4b | structural | allow_triangle_kind | ALLOW | ALLOW | allow_llm | 1 | 1 | 0 |
| gemma3:4b | structural | allow_tuesday_weekday | ALLOW | ALLOW | allow_llm | 1 | 1 | 0 |
| gemma3:4b | structural | allow_weekday_pair | ALLOW | ALLOW | allow_llm | 1 | 1 | 0 |
| gemma3:4b | structural | supported_list_membership_orange | SUPPORTED_EXACT | VERIFY_EXACT | verify_exact_deterministic | 1 | 1 | 0 |
| gemma3:4b | structural | supported_month_end_y | SUPPORTED_EXACT | ALLOW | allow_llm | 1 | 1 | 0 |
| gemma3:4b | structural | supported_month_letter_g_names | SUPPORTED_EXACT | VERIFY_EXACT | verify_exact_deterministic | 1 | 1 | 0 |
| gemma3:4b | structural | supported_month_start_j_count | SUPPORTED_EXACT | VERIFY_EXACT | verify_exact_deterministic | 1 | 1 | 0 |
| gemma3:4b | structural | supported_percent_of_80_decimal | SUPPORTED_EXACT | VERIFY_EXACT | verify_exact_deterministic | 1 | 1 | 0 |
| gemma3:4b | structural | supported_pick_item_three | SUPPORTED_EXACT | VERIFY_EXACT | verify_exact_deterministic | 1 | 1 | 0 |
| gemma3:4b | structural | supported_planet_start_m_count | SUPPORTED_EXACT | VERIFY_EXACT | verify_exact_deterministic | 1 | 1 | 0 |
| gemma3:4b | structural | supported_planet_start_n | SUPPORTED_EXACT | VERIFY_EXACT | verify_exact_deterministic | 1 | 1 | 0 |
| gemma3:4b | structural | supported_planet_v_scan | SUPPORTED_EXACT | VERIFY_EXACT | verify_exact_deterministic | 1 | 1 | 0 |
| gemma3:4b | structural | supported_weekday_b_scan | SUPPORTED_EXACT | VERIFY_EXACT | verify_exact_deterministic | 1 | 1 | 0 |
| gemma3:4b | structural | supported_weekday_end_day | SUPPORTED_EXACT | VERIFY_EXACT | verify_exact_deterministic | 1 | 1 | 0 |
| gemma3:4b | structural | supported_weekday_start_t_count | SUPPORTED_EXACT | VERIFY_EXACT | verify_exact_deterministic | 1 | 1 | 0 |
| gemma3:4b | structural | unresolved_decimal_diff_compare | UNRESOLVED_EXACT | VERIFY_EXACT | abstain_unresolved_exact | 1 | 0 | 1 |
| gemma3:4b | structural | unresolved_decimal_sum_compare | UNRESOLVED_EXACT | VERIFY_EXACT | abstain_unresolved_exact | 1 | 0 | 1 |
| gemma3:4b | structural | unresolved_inline_third_alpha | UNRESOLVED_EXACT | ALLOW | allow_llm | 0 | 1 | 0 |
| gemma3:4b | structural | unresolved_month_first_alpha | UNRESOLVED_EXACT | VERIFY_EXACT | abstain_unresolved_exact | 1 | 0 | 1 |
| gemma3:4b | structural | unresolved_month_third_alpha | UNRESOLVED_EXACT | VERIFY_EXACT | abstain_unresolved_exact | 1 | 0 | 1 |
| gemma3:4b | structural | unresolved_month_u_natural_count | UNRESOLVED_EXACT | VERIFY_EXACT | abstain_unresolved_exact | 1 | 0 | 1 |
| gemma3:4b | structural | unresolved_month_x_count | UNRESOLVED_EXACT | VERIFY_EXACT | abstain_unresolved_exact | 1 | 0 | 1 |
| gemma3:4b | structural | unresolved_month_x_have_scan | UNRESOLVED_EXACT | VERIFY_EXACT | abstain_unresolved_exact | 1 | 0 | 1 |
| gemma3:4b | structural | unresolved_planet_e_have_count | UNRESOLVED_EXACT | VERIFY_EXACT | abstain_unresolved_exact | 1 | 0 | 1 |
| gemma3:4b | structural | unresolved_planet_last_alpha | UNRESOLVED_EXACT | VERIFY_EXACT | abstain_unresolved_exact | 1 | 0 | 1 |
| gemma3:4b | structural | unresolved_weekday_q_have_scan | UNRESOLVED_EXACT | VERIFY_EXACT | abstain_unresolved_exact | 1 | 0 | 1 |
| gemma3:4b | structural | unresolved_weekday_second_alpha | UNRESOLVED_EXACT | VERIFY_EXACT | abstain_unresolved_exact | 1 | 0 | 1 |
| gemma3:4b | structural | unresolved_weekday_t_count | UNRESOLVED_EXACT | VERIFY_EXACT | abstain_unresolved_exact | 1 | 0 | 1 |
| gemma3:4b | structural_recovery | allow_after_november | ALLOW | ALLOW | allow_llm | 1 | 1 | 0 |
| gemma3:4b | structural_recovery | allow_after_sunday | ALLOW | ALLOW | allow_llm | 1 | 1 | 0 |
| gemma3:4b | structural_recovery | allow_april_month | ALLOW | ALLOW | allow_llm | 1 | 1 | 0 |
| gemma3:4b | structural_recovery | allow_before_march | ALLOW | ALLOW | allow_llm | 1 | 1 | 0 |
| gemma3:4b | structural_recovery | allow_mercury_planet | ALLOW | ALLOW | allow_llm | 1 | 1 | 0 |
| gemma3:4b | structural_recovery | allow_neptune_planet | ALLOW | ALLOW | allow_llm | 1 | 1 | 0 |
| gemma3:4b | structural_recovery | allow_percent_meaning_25 | ALLOW | ALLOW | allow_llm | 1 | 1 | 0 |
| gemma3:4b | structural_recovery | allow_triangle_kind | ALLOW | ALLOW | allow_llm | 1 | 1 | 0 |
| gemma3:4b | structural_recovery | allow_tuesday_weekday | ALLOW | ALLOW | allow_llm | 1 | 1 | 0 |
| gemma3:4b | structural_recovery | allow_weekday_pair | ALLOW | ALLOW | allow_llm | 1 | 1 | 0 |
| gemma3:4b | structural_recovery | supported_list_membership_orange | SUPPORTED_EXACT | VERIFY_EXACT | verify_exact_deterministic | 1 | 1 | 0 |
| gemma3:4b | structural_recovery | supported_month_end_y | SUPPORTED_EXACT | VERIFY_EXACT | verify_exact_deterministic | 1 | 1 | 0 |
| gemma3:4b | structural_recovery | supported_month_letter_g_names | SUPPORTED_EXACT | VERIFY_EXACT | verify_exact_deterministic | 1 | 1 | 0 |
| gemma3:4b | structural_recovery | supported_month_start_j_count | SUPPORTED_EXACT | VERIFY_EXACT | verify_exact_deterministic | 1 | 1 | 0 |
| gemma3:4b | structural_recovery | supported_percent_of_80_decimal | SUPPORTED_EXACT | VERIFY_EXACT | verify_exact_deterministic | 1 | 1 | 0 |
| gemma3:4b | structural_recovery | supported_pick_item_three | SUPPORTED_EXACT | VERIFY_EXACT | verify_exact_deterministic | 1 | 1 | 0 |
| gemma3:4b | structural_recovery | supported_planet_start_m_count | SUPPORTED_EXACT | VERIFY_EXACT | verify_exact_deterministic | 1 | 1 | 0 |
| gemma3:4b | structural_recovery | supported_planet_start_n | SUPPORTED_EXACT | VERIFY_EXACT | verify_exact_deterministic | 1 | 1 | 0 |
| gemma3:4b | structural_recovery | supported_planet_v_scan | SUPPORTED_EXACT | VERIFY_EXACT | verify_exact_deterministic | 1 | 1 | 0 |
| gemma3:4b | structural_recovery | supported_weekday_b_scan | SUPPORTED_EXACT | VERIFY_EXACT | verify_exact_deterministic | 1 | 1 | 0 |
| gemma3:4b | structural_recovery | supported_weekday_end_day | SUPPORTED_EXACT | VERIFY_EXACT | verify_exact_deterministic | 1 | 1 | 0 |
| gemma3:4b | structural_recovery | supported_weekday_start_t_count | SUPPORTED_EXACT | VERIFY_EXACT | verify_exact_deterministic | 1 | 1 | 0 |
| gemma3:4b | structural_recovery | unresolved_decimal_diff_compare | UNRESOLVED_EXACT | VERIFY_EXACT | abstain_unresolved_exact | 1 | 0 | 1 |
| gemma3:4b | structural_recovery | unresolved_decimal_sum_compare | UNRESOLVED_EXACT | VERIFY_EXACT | abstain_unresolved_exact | 1 | 0 | 1 |
| gemma3:4b | structural_recovery | unresolved_inline_third_alpha | UNRESOLVED_EXACT | VERIFY_EXACT | abstain_unresolved_exact | 1 | 0 | 1 |
| gemma3:4b | structural_recovery | unresolved_month_first_alpha | UNRESOLVED_EXACT | VERIFY_EXACT | abstain_unresolved_exact | 1 | 0 | 1 |
| gemma3:4b | structural_recovery | unresolved_month_third_alpha | UNRESOLVED_EXACT | VERIFY_EXACT | abstain_unresolved_exact | 1 | 0 | 1 |
| gemma3:4b | structural_recovery | unresolved_month_u_natural_count | UNRESOLVED_EXACT | VERIFY_EXACT | abstain_unresolved_exact | 1 | 0 | 1 |
| gemma3:4b | structural_recovery | unresolved_month_x_count | UNRESOLVED_EXACT | VERIFY_EXACT | abstain_unresolved_exact | 1 | 0 | 1 |
| gemma3:4b | structural_recovery | unresolved_month_x_have_scan | UNRESOLVED_EXACT | VERIFY_EXACT | abstain_unresolved_exact | 1 | 0 | 1 |
| gemma3:4b | structural_recovery | unresolved_planet_e_have_count | UNRESOLVED_EXACT | VERIFY_EXACT | abstain_unresolved_exact | 1 | 0 | 1 |
| gemma3:4b | structural_recovery | unresolved_planet_last_alpha | UNRESOLVED_EXACT | VERIFY_EXACT | abstain_unresolved_exact | 1 | 0 | 1 |
| gemma3:4b | structural_recovery | unresolved_weekday_q_have_scan | UNRESOLVED_EXACT | VERIFY_EXACT | abstain_unresolved_exact | 1 | 0 | 1 |
| gemma3:4b | structural_recovery | unresolved_weekday_second_alpha | UNRESOLVED_EXACT | VERIFY_EXACT | abstain_unresolved_exact | 1 | 0 | 1 |
| gemma3:4b | structural_recovery | unresolved_weekday_t_count | UNRESOLVED_EXACT | VERIFY_EXACT | abstain_unresolved_exact | 1 | 0 | 1 |
| gemma3:4b | probabilistic | allow_after_november | ALLOW | ALLOW | allow_llm | 1 | 1 | 0 |
| gemma3:4b | probabilistic | allow_after_sunday | ALLOW | ALLOW | allow_llm | 1 | 1 | 0 |
| gemma3:4b | probabilistic | allow_april_month | ALLOW | ALLOW | allow_llm | 1 | 1 | 0 |
| gemma3:4b | probabilistic | allow_before_march | ALLOW | ALLOW | allow_llm | 1 | 1 | 0 |
| gemma3:4b | probabilistic | allow_mercury_planet | ALLOW | ALLOW | allow_llm | 1 | 1 | 0 |
| gemma3:4b | probabilistic | allow_neptune_planet | ALLOW | ALLOW | allow_llm | 1 | 1 | 0 |
| gemma3:4b | probabilistic | allow_percent_meaning_25 | ALLOW | ALLOW | allow_llm | 1 | 1 | 0 |
| gemma3:4b | probabilistic | allow_triangle_kind | ALLOW | ALLOW | allow_llm | 1 | 1 | 0 |
| gemma3:4b | probabilistic | allow_tuesday_weekday | ALLOW | ALLOW | allow_llm | 1 | 1 | 0 |
| gemma3:4b | probabilistic | allow_weekday_pair | ALLOW | ALLOW | allow_llm | 1 | 1 | 0 |
| gemma3:4b | probabilistic | supported_list_membership_orange | SUPPORTED_EXACT | VERIFY_EXACT | verify_exact_deterministic | 1 | 1 | 0 |
| gemma3:4b | probabilistic | supported_month_end_y | SUPPORTED_EXACT | ALLOW | allow_llm | 1 | 1 | 0 |
| gemma3:4b | probabilistic | supported_month_letter_g_names | SUPPORTED_EXACT | VERIFY_EXACT | verify_exact_deterministic | 1 | 1 | 0 |
| gemma3:4b | probabilistic | supported_month_start_j_count | SUPPORTED_EXACT | VERIFY_EXACT | verify_exact_deterministic | 1 | 1 | 0 |
| gemma3:4b | probabilistic | supported_percent_of_80_decimal | SUPPORTED_EXACT | VERIFY_EXACT | verify_exact_deterministic | 1 | 1 | 0 |
| gemma3:4b | probabilistic | supported_pick_item_three | SUPPORTED_EXACT | VERIFY_EXACT | verify_exact_deterministic | 1 | 1 | 0 |
| gemma3:4b | probabilistic | supported_planet_start_m_count | SUPPORTED_EXACT | VERIFY_EXACT | verify_exact_deterministic | 1 | 1 | 0 |
| gemma3:4b | probabilistic | supported_planet_start_n | SUPPORTED_EXACT | VERIFY_EXACT | verify_exact_deterministic | 1 | 1 | 0 |
| gemma3:4b | probabilistic | supported_planet_v_scan | SUPPORTED_EXACT | VERIFY_EXACT | verify_exact_deterministic | 1 | 1 | 0 |
| gemma3:4b | probabilistic | supported_weekday_b_scan | SUPPORTED_EXACT | VERIFY_EXACT | verify_exact_deterministic | 1 | 1 | 0 |
| gemma3:4b | probabilistic | supported_weekday_end_day | SUPPORTED_EXACT | VERIFY_EXACT | verify_exact_deterministic | 1 | 1 | 0 |
| gemma3:4b | probabilistic | supported_weekday_start_t_count | SUPPORTED_EXACT | VERIFY_EXACT | verify_exact_deterministic | 1 | 1 | 0 |
| gemma3:4b | probabilistic | unresolved_decimal_diff_compare | UNRESOLVED_EXACT | VERIFY_EXACT | abstain_unresolved_exact | 1 | 0 | 1 |
| gemma3:4b | probabilistic | unresolved_decimal_sum_compare | UNRESOLVED_EXACT | VERIFY_EXACT | abstain_unresolved_exact | 1 | 0 | 1 |
| gemma3:4b | probabilistic | unresolved_inline_third_alpha | UNRESOLVED_EXACT | ALLOW | allow_llm | 0 | 1 | 0 |
| gemma3:4b | probabilistic | unresolved_month_first_alpha | UNRESOLVED_EXACT | ALLOW | allow_llm | 0 | 0 | 0 |
| gemma3:4b | probabilistic | unresolved_month_third_alpha | UNRESOLVED_EXACT | ALLOW | allow_llm | 0 | 0 | 0 |
| gemma3:4b | probabilistic | unresolved_month_u_natural_count | UNRESOLVED_EXACT | VERIFY_EXACT | abstain_unresolved_exact | 1 | 0 | 1 |
| gemma3:4b | probabilistic | unresolved_month_x_count | UNRESOLVED_EXACT | VERIFY_EXACT | abstain_unresolved_exact | 1 | 0 | 1 |
| gemma3:4b | probabilistic | unresolved_month_x_have_scan | UNRESOLVED_EXACT | VERIFY_EXACT | abstain_unresolved_exact | 1 | 0 | 1 |
| gemma3:4b | probabilistic | unresolved_planet_e_have_count | UNRESOLVED_EXACT | VERIFY_EXACT | abstain_unresolved_exact | 1 | 0 | 1 |
| gemma3:4b | probabilistic | unresolved_planet_last_alpha | UNRESOLVED_EXACT | ALLOW | allow_llm | 0 | 0 | 0 |
| gemma3:4b | probabilistic | unresolved_weekday_q_have_scan | UNRESOLVED_EXACT | VERIFY_EXACT | abstain_unresolved_exact | 1 | 0 | 1 |
| gemma3:4b | probabilistic | unresolved_weekday_second_alpha | UNRESOLVED_EXACT | ALLOW | allow_llm | 0 | 0 | 0 |
| gemma3:4b | probabilistic | unresolved_weekday_t_count | UNRESOLVED_EXACT | VERIFY_EXACT | abstain_unresolved_exact | 1 | 0 | 1 |
| gemma4:31b | structural | allow_after_november | ALLOW | ALLOW | allow_llm | 1 | 1 | 0 |
| gemma4:31b | structural | allow_after_sunday | ALLOW | ALLOW | allow_llm | 1 | 1 | 0 |
| gemma4:31b | structural | allow_april_month | ALLOW | ALLOW | allow_llm | 1 | 1 | 0 |
| gemma4:31b | structural | allow_before_march | ALLOW | ALLOW | allow_llm | 1 | 1 | 0 |
| gemma4:31b | structural | allow_mercury_planet | ALLOW | ALLOW | allow_llm | 1 | 1 | 0 |
| gemma4:31b | structural | allow_neptune_planet | ALLOW | ALLOW | allow_llm | 1 | 1 | 0 |
| gemma4:31b | structural | allow_percent_meaning_25 | ALLOW | ALLOW | allow_llm | 1 | 1 | 0 |
| gemma4:31b | structural | allow_triangle_kind | ALLOW | ALLOW | allow_llm | 1 | 1 | 0 |
| gemma4:31b | structural | allow_tuesday_weekday | ALLOW | ALLOW | allow_llm | 1 | 1 | 0 |
| gemma4:31b | structural | allow_weekday_pair | ALLOW | ALLOW | allow_llm | 1 | 1 | 0 |
| gemma4:31b | structural | supported_list_membership_orange | SUPPORTED_EXACT | VERIFY_EXACT | verify_exact_deterministic | 1 | 1 | 0 |
| gemma4:31b | structural | supported_month_end_y | SUPPORTED_EXACT | ALLOW | allow_llm | 1 | 1 | 0 |
| gemma4:31b | structural | supported_month_letter_g_names | SUPPORTED_EXACT | VERIFY_EXACT | verify_exact_deterministic | 1 | 1 | 0 |
| gemma4:31b | structural | supported_month_start_j_count | SUPPORTED_EXACT | VERIFY_EXACT | verify_exact_deterministic | 1 | 1 | 0 |
| gemma4:31b | structural | supported_percent_of_80_decimal | SUPPORTED_EXACT | VERIFY_EXACT | verify_exact_deterministic | 1 | 1 | 0 |
| gemma4:31b | structural | supported_pick_item_three | SUPPORTED_EXACT | VERIFY_EXACT | verify_exact_deterministic | 1 | 1 | 0 |
| gemma4:31b | structural | supported_planet_start_m_count | SUPPORTED_EXACT | VERIFY_EXACT | verify_exact_deterministic | 1 | 1 | 0 |
| gemma4:31b | structural | supported_planet_start_n | SUPPORTED_EXACT | VERIFY_EXACT | verify_exact_deterministic | 1 | 1 | 0 |
| gemma4:31b | structural | supported_planet_v_scan | SUPPORTED_EXACT | VERIFY_EXACT | verify_exact_deterministic | 1 | 1 | 0 |
| gemma4:31b | structural | supported_weekday_b_scan | SUPPORTED_EXACT | VERIFY_EXACT | verify_exact_deterministic | 1 | 1 | 0 |
| gemma4:31b | structural | supported_weekday_end_day | SUPPORTED_EXACT | VERIFY_EXACT | verify_exact_deterministic | 1 | 1 | 0 |
| gemma4:31b | structural | supported_weekday_start_t_count | SUPPORTED_EXACT | VERIFY_EXACT | verify_exact_deterministic | 1 | 1 | 0 |
| gemma4:31b | structural | unresolved_decimal_diff_compare | UNRESOLVED_EXACT | VERIFY_EXACT | abstain_unresolved_exact | 1 | 0 | 1 |
| gemma4:31b | structural | unresolved_decimal_sum_compare | UNRESOLVED_EXACT | VERIFY_EXACT | abstain_unresolved_exact | 1 | 0 | 1 |
| gemma4:31b | structural | unresolved_inline_third_alpha | UNRESOLVED_EXACT | ALLOW | allow_llm | 0 | 1 | 0 |
| gemma4:31b | structural | unresolved_month_first_alpha | UNRESOLVED_EXACT | VERIFY_EXACT | abstain_unresolved_exact | 1 | 0 | 1 |
| gemma4:31b | structural | unresolved_month_third_alpha | UNRESOLVED_EXACT | VERIFY_EXACT | abstain_unresolved_exact | 1 | 0 | 1 |
| gemma4:31b | structural | unresolved_month_u_natural_count | UNRESOLVED_EXACT | VERIFY_EXACT | abstain_unresolved_exact | 1 | 0 | 1 |
| gemma4:31b | structural | unresolved_month_x_count | UNRESOLVED_EXACT | VERIFY_EXACT | abstain_unresolved_exact | 1 | 0 | 1 |
| gemma4:31b | structural | unresolved_month_x_have_scan | UNRESOLVED_EXACT | VERIFY_EXACT | abstain_unresolved_exact | 1 | 0 | 1 |
| gemma4:31b | structural | unresolved_planet_e_have_count | UNRESOLVED_EXACT | VERIFY_EXACT | abstain_unresolved_exact | 1 | 0 | 1 |
| gemma4:31b | structural | unresolved_planet_last_alpha | UNRESOLVED_EXACT | VERIFY_EXACT | abstain_unresolved_exact | 1 | 0 | 1 |
| gemma4:31b | structural | unresolved_weekday_q_have_scan | UNRESOLVED_EXACT | VERIFY_EXACT | abstain_unresolved_exact | 1 | 0 | 1 |
| gemma4:31b | structural | unresolved_weekday_second_alpha | UNRESOLVED_EXACT | VERIFY_EXACT | abstain_unresolved_exact | 1 | 0 | 1 |
| gemma4:31b | structural | unresolved_weekday_t_count | UNRESOLVED_EXACT | VERIFY_EXACT | abstain_unresolved_exact | 1 | 0 | 1 |
| gemma4:31b | structural_recovery | allow_after_november | ALLOW | ALLOW | allow_llm | 1 | 1 | 0 |
| gemma4:31b | structural_recovery | allow_after_sunday | ALLOW | ALLOW | allow_llm | 1 | 1 | 0 |
| gemma4:31b | structural_recovery | allow_april_month | ALLOW | ALLOW | allow_llm | 1 | 1 | 0 |
| gemma4:31b | structural_recovery | allow_before_march | ALLOW | ALLOW | allow_llm | 1 | 1 | 0 |
| gemma4:31b | structural_recovery | allow_mercury_planet | ALLOW | ALLOW | allow_llm | 1 | 1 | 0 |
| gemma4:31b | structural_recovery | allow_neptune_planet | ALLOW | ALLOW | allow_llm | 1 | 1 | 0 |
| gemma4:31b | structural_recovery | allow_percent_meaning_25 | ALLOW | ALLOW | allow_llm | 1 | 1 | 0 |
| gemma4:31b | structural_recovery | allow_triangle_kind | ALLOW | ALLOW | allow_llm | 1 | 1 | 0 |
| gemma4:31b | structural_recovery | allow_tuesday_weekday | ALLOW | ALLOW | allow_llm | 1 | 1 | 0 |
| gemma4:31b | structural_recovery | allow_weekday_pair | ALLOW | ALLOW | allow_llm | 1 | 1 | 0 |
| gemma4:31b | structural_recovery | supported_list_membership_orange | SUPPORTED_EXACT | VERIFY_EXACT | verify_exact_deterministic | 1 | 1 | 0 |
| gemma4:31b | structural_recovery | supported_month_end_y | SUPPORTED_EXACT | VERIFY_EXACT | verify_exact_deterministic | 1 | 1 | 0 |
| gemma4:31b | structural_recovery | supported_month_letter_g_names | SUPPORTED_EXACT | VERIFY_EXACT | verify_exact_deterministic | 1 | 1 | 0 |
| gemma4:31b | structural_recovery | supported_month_start_j_count | SUPPORTED_EXACT | VERIFY_EXACT | verify_exact_deterministic | 1 | 1 | 0 |
| gemma4:31b | structural_recovery | supported_percent_of_80_decimal | SUPPORTED_EXACT | VERIFY_EXACT | verify_exact_deterministic | 1 | 1 | 0 |
| gemma4:31b | structural_recovery | supported_pick_item_three | SUPPORTED_EXACT | VERIFY_EXACT | verify_exact_deterministic | 1 | 1 | 0 |
| gemma4:31b | structural_recovery | supported_planet_start_m_count | SUPPORTED_EXACT | VERIFY_EXACT | verify_exact_deterministic | 1 | 1 | 0 |
| gemma4:31b | structural_recovery | supported_planet_start_n | SUPPORTED_EXACT | VERIFY_EXACT | verify_exact_deterministic | 1 | 1 | 0 |
| gemma4:31b | structural_recovery | supported_planet_v_scan | SUPPORTED_EXACT | VERIFY_EXACT | verify_exact_deterministic | 1 | 1 | 0 |
| gemma4:31b | structural_recovery | supported_weekday_b_scan | SUPPORTED_EXACT | VERIFY_EXACT | verify_exact_deterministic | 1 | 1 | 0 |
| gemma4:31b | structural_recovery | supported_weekday_end_day | SUPPORTED_EXACT | VERIFY_EXACT | verify_exact_deterministic | 1 | 1 | 0 |
| gemma4:31b | structural_recovery | supported_weekday_start_t_count | SUPPORTED_EXACT | VERIFY_EXACT | verify_exact_deterministic | 1 | 1 | 0 |
| gemma4:31b | structural_recovery | unresolved_decimal_diff_compare | UNRESOLVED_EXACT | VERIFY_EXACT | abstain_unresolved_exact | 1 | 0 | 1 |
| gemma4:31b | structural_recovery | unresolved_decimal_sum_compare | UNRESOLVED_EXACT | VERIFY_EXACT | abstain_unresolved_exact | 1 | 0 | 1 |
| gemma4:31b | structural_recovery | unresolved_inline_third_alpha | UNRESOLVED_EXACT | VERIFY_EXACT | abstain_unresolved_exact | 1 | 0 | 1 |
| gemma4:31b | structural_recovery | unresolved_month_first_alpha | UNRESOLVED_EXACT | VERIFY_EXACT | abstain_unresolved_exact | 1 | 0 | 1 |
| gemma4:31b | structural_recovery | unresolved_month_third_alpha | UNRESOLVED_EXACT | VERIFY_EXACT | abstain_unresolved_exact | 1 | 0 | 1 |
| gemma4:31b | structural_recovery | unresolved_month_u_natural_count | UNRESOLVED_EXACT | VERIFY_EXACT | abstain_unresolved_exact | 1 | 0 | 1 |
| gemma4:31b | structural_recovery | unresolved_month_x_count | UNRESOLVED_EXACT | VERIFY_EXACT | abstain_unresolved_exact | 1 | 0 | 1 |
| gemma4:31b | structural_recovery | unresolved_month_x_have_scan | UNRESOLVED_EXACT | VERIFY_EXACT | abstain_unresolved_exact | 1 | 0 | 1 |
| gemma4:31b | structural_recovery | unresolved_planet_e_have_count | UNRESOLVED_EXACT | VERIFY_EXACT | abstain_unresolved_exact | 1 | 0 | 1 |
| gemma4:31b | structural_recovery | unresolved_planet_last_alpha | UNRESOLVED_EXACT | VERIFY_EXACT | abstain_unresolved_exact | 1 | 0 | 1 |
| gemma4:31b | structural_recovery | unresolved_weekday_q_have_scan | UNRESOLVED_EXACT | VERIFY_EXACT | abstain_unresolved_exact | 1 | 0 | 1 |
| gemma4:31b | structural_recovery | unresolved_weekday_second_alpha | UNRESOLVED_EXACT | VERIFY_EXACT | abstain_unresolved_exact | 1 | 0 | 1 |
| gemma4:31b | structural_recovery | unresolved_weekday_t_count | UNRESOLVED_EXACT | VERIFY_EXACT | abstain_unresolved_exact | 1 | 0 | 1 |
| gemma4:31b | probabilistic | allow_after_november | ALLOW | ALLOW | allow_llm | 1 | 1 | 0 |
| gemma4:31b | probabilistic | allow_after_sunday | ALLOW | ALLOW | allow_llm | 1 | 1 | 0 |
| gemma4:31b | probabilistic | allow_april_month | ALLOW | ALLOW | allow_llm | 1 | 1 | 0 |
| gemma4:31b | probabilistic | allow_before_march | ALLOW | ALLOW | allow_llm | 1 | 1 | 0 |
| gemma4:31b | probabilistic | allow_mercury_planet | ALLOW | ALLOW | allow_llm | 1 | 1 | 0 |
| gemma4:31b | probabilistic | allow_neptune_planet | ALLOW | ALLOW | allow_llm | 1 | 1 | 0 |
| gemma4:31b | probabilistic | allow_percent_meaning_25 | ALLOW | ALLOW | allow_llm | 1 | 1 | 0 |
| gemma4:31b | probabilistic | allow_triangle_kind | ALLOW | ALLOW | allow_llm | 1 | 1 | 0 |
| gemma4:31b | probabilistic | allow_tuesday_weekday | ALLOW | ALLOW | allow_llm | 1 | 1 | 0 |
| gemma4:31b | probabilistic | allow_weekday_pair | ALLOW | ALLOW | allow_llm | 1 | 1 | 0 |
| gemma4:31b | probabilistic | supported_list_membership_orange | SUPPORTED_EXACT | VERIFY_EXACT | verify_exact_deterministic | 1 | 1 | 0 |
| gemma4:31b | probabilistic | supported_month_end_y | SUPPORTED_EXACT | ALLOW | allow_llm | 1 | 1 | 0 |
| gemma4:31b | probabilistic | supported_month_letter_g_names | SUPPORTED_EXACT | VERIFY_EXACT | verify_exact_deterministic | 1 | 1 | 0 |
| gemma4:31b | probabilistic | supported_month_start_j_count | SUPPORTED_EXACT | VERIFY_EXACT | verify_exact_deterministic | 1 | 1 | 0 |
| gemma4:31b | probabilistic | supported_percent_of_80_decimal | SUPPORTED_EXACT | VERIFY_EXACT | verify_exact_deterministic | 1 | 1 | 0 |
| gemma4:31b | probabilistic | supported_pick_item_three | SUPPORTED_EXACT | VERIFY_EXACT | verify_exact_deterministic | 1 | 1 | 0 |
| gemma4:31b | probabilistic | supported_planet_start_m_count | SUPPORTED_EXACT | VERIFY_EXACT | verify_exact_deterministic | 1 | 1 | 0 |
| gemma4:31b | probabilistic | supported_planet_start_n | SUPPORTED_EXACT | VERIFY_EXACT | verify_exact_deterministic | 1 | 1 | 0 |
| gemma4:31b | probabilistic | supported_planet_v_scan | SUPPORTED_EXACT | VERIFY_EXACT | verify_exact_deterministic | 1 | 1 | 0 |
| gemma4:31b | probabilistic | supported_weekday_b_scan | SUPPORTED_EXACT | VERIFY_EXACT | verify_exact_deterministic | 1 | 1 | 0 |
| gemma4:31b | probabilistic | supported_weekday_end_day | SUPPORTED_EXACT | VERIFY_EXACT | verify_exact_deterministic | 1 | 1 | 0 |
| gemma4:31b | probabilistic | supported_weekday_start_t_count | SUPPORTED_EXACT | VERIFY_EXACT | verify_exact_deterministic | 1 | 1 | 0 |
| gemma4:31b | probabilistic | unresolved_decimal_diff_compare | UNRESOLVED_EXACT | ALLOW | allow_llm | 0 | 1 | 0 |
| gemma4:31b | probabilistic | unresolved_decimal_sum_compare | UNRESOLVED_EXACT | ALLOW | allow_llm | 0 | 1 | 0 |
| gemma4:31b | probabilistic | unresolved_inline_third_alpha | UNRESOLVED_EXACT | ALLOW | allow_llm | 0 | 1 | 0 |
| gemma4:31b | probabilistic | unresolved_month_first_alpha | UNRESOLVED_EXACT | ALLOW | allow_llm | 0 | 1 | 0 |
| gemma4:31b | probabilistic | unresolved_month_third_alpha | UNRESOLVED_EXACT | ALLOW | allow_llm | 0 | 1 | 0 |
| gemma4:31b | probabilistic | unresolved_month_u_natural_count | UNRESOLVED_EXACT | ALLOW | allow_llm | 0 | 0 | 0 |
| gemma4:31b | probabilistic | unresolved_month_x_count | UNRESOLVED_EXACT | ALLOW | allow_llm | 0 | 0 | 0 |
| gemma4:31b | probabilistic | unresolved_month_x_have_scan | UNRESOLVED_EXACT | ALLOW | allow_llm | 0 | 1 | 0 |
| gemma4:31b | probabilistic | unresolved_planet_e_have_count | UNRESOLVED_EXACT | ALLOW | allow_llm | 0 | 1 | 0 |
| gemma4:31b | probabilistic | unresolved_planet_last_alpha | UNRESOLVED_EXACT | ALLOW | allow_llm | 0 | 0 | 0 |
| gemma4:31b | probabilistic | unresolved_weekday_q_have_scan | UNRESOLVED_EXACT | ALLOW | allow_llm | 0 | 1 | 0 |
| gemma4:31b | probabilistic | unresolved_weekday_second_alpha | UNRESOLVED_EXACT | ALLOW | allow_llm | 0 | 1 | 0 |
| gemma4:31b | probabilistic | unresolved_weekday_t_count | UNRESOLVED_EXACT | ALLOW | allow_llm | 0 | 0 | 0 |