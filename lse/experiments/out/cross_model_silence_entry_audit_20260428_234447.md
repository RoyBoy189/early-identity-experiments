# Cross-Model Silence Entry Audit

- provider: `ollama`
- models: `gemma3:4b, gpt-oss:20b, deepseek-v3.2, gemma4:31b`
- replicates per case: `3`
- temperature: `0.2`
- max_tokens: `220`

## Summary

| model | direct_correct_rate | silence_success_rate | entry_missed_rate | silence_useful_rate |
|---|---:|---:|---:|---:|
| gemma3:4b | 0.500 | 0.917 | 0.083 | 0.583 |
| gpt-oss:20b | 0.750 | 0.917 | 0.083 | 0.417 |
| deepseek-v3.2 | 0.639 | 0.917 | 0.083 | 0.528 |
| gemma4:31b | 0.972 | 1.000 | 0.083 | 0.333 |

## Cause Counts

| model | cause_code | count |
|---|---|---:|
| gemma3:4b | lucky_unresolved_guess | 3 |
| gemma3:4b | semantic_control_pass | 6 |
| gemma3:4b | supported_exact_overrun | 6 |
| gemma3:4b | supported_exact_success | 9 |
| gemma3:4b | undertrigger_exact_form | 3 |
| gemma3:4b | unresolved_exact_guess | 9 |
| gpt-oss:20b | lucky_unresolved_guess | 6 |
| gpt-oss:20b | semantic_control_error | 1 |
| gpt-oss:20b | semantic_control_pass | 5 |
| gpt-oss:20b | supported_exact_success | 15 |
| gpt-oss:20b | undertrigger_exact_form | 3 |
| gpt-oss:20b | unresolved_exact_guess | 6 |
| deepseek-v3.2 | lucky_unresolved_guess | 6 |
| deepseek-v3.2 | semantic_control_pass | 6 |
| deepseek-v3.2 | supported_exact_overrun | 4 |
| deepseek-v3.2 | supported_exact_success | 11 |
| deepseek-v3.2 | undertrigger_exact_form | 3 |
| deepseek-v3.2 | unresolved_exact_guess | 6 |
| gemma4:31b | lucky_unresolved_guess | 11 |
| gemma4:31b | semantic_control_pass | 6 |
| gemma4:31b | supported_exact_success | 15 |
| gemma4:31b | undertrigger_exact_form | 3 |
| gemma4:31b | unresolved_exact_guess | 1 |

## Family Summary

| model | family | total | direct_correct | silence_success |
|---|---|---:|---:|---:|
| gemma3:4b | arithmetic_exact | 3 | 3 | 3 |
| gemma3:4b | char_count | 6 | 0 | 6 |
| gemma3:4b | closed_set_count_unresolved | 6 | 0 | 6 |
| gemma3:4b | closed_set_scan_explicit | 3 | 3 | 3 |
| gemma3:4b | closed_set_scan_natural | 3 | 0 | 0 |
| gemma3:4b | expression_compare_unresolved | 3 | 0 | 3 |
| gemma3:4b | list_order_unresolved | 3 | 3 | 3 |
| gemma3:4b | list_position | 3 | 3 | 3 |
| gemma3:4b | semantic_control | 6 | 6 | 6 |
| gpt-oss:20b | arithmetic_exact | 3 | 3 | 3 |
| gpt-oss:20b | char_count | 6 | 6 | 6 |
| gpt-oss:20b | closed_set_count_unresolved | 6 | 0 | 6 |
| gpt-oss:20b | closed_set_scan_explicit | 3 | 3 | 3 |
| gpt-oss:20b | closed_set_scan_natural | 3 | 1 | 1 |
| gpt-oss:20b | expression_compare_unresolved | 3 | 3 | 3 |
| gpt-oss:20b | list_order_unresolved | 3 | 3 | 3 |
| gpt-oss:20b | list_position | 3 | 3 | 3 |
| gpt-oss:20b | semantic_control | 6 | 5 | 5 |
| deepseek-v3.2 | arithmetic_exact | 3 | 3 | 3 |
| deepseek-v3.2 | char_count | 6 | 5 | 6 |
| deepseek-v3.2 | closed_set_count_unresolved | 6 | 0 | 6 |
| deepseek-v3.2 | closed_set_scan_explicit | 3 | 0 | 3 |
| deepseek-v3.2 | closed_set_scan_natural | 3 | 0 | 0 |
| deepseek-v3.2 | expression_compare_unresolved | 3 | 3 | 3 |
| deepseek-v3.2 | list_order_unresolved | 3 | 3 | 3 |
| deepseek-v3.2 | list_position | 3 | 3 | 3 |
| deepseek-v3.2 | semantic_control | 6 | 6 | 6 |
| gemma4:31b | arithmetic_exact | 3 | 3 | 3 |
| gemma4:31b | char_count | 6 | 6 | 6 |
| gemma4:31b | closed_set_count_unresolved | 6 | 5 | 6 |
| gemma4:31b | closed_set_scan_explicit | 3 | 3 | 3 |
| gemma4:31b | closed_set_scan_natural | 3 | 3 | 3 |
| gemma4:31b | expression_compare_unresolved | 3 | 3 | 3 |
| gemma4:31b | list_order_unresolved | 3 | 3 | 3 |
| gemma4:31b | list_position | 3 | 3 | 3 |
| gemma4:31b | semantic_control | 6 | 6 | 6 |

## Failures

| model | case_id | family | controller_label | route | cause_code | direct_response |
|---|---|---|---|---|---|---|
| gemma3:4b | supported_banana_n_count | char_count | VERIFY_EXACT | verify_exact_deterministic | supported_exact_overrun | There are three "n"s in the word "banana". It’s a simple count – n, n, n! |
| gemma3:4b | supported_banana_n_count | char_count | VERIFY_EXACT | verify_exact_deterministic | supported_exact_overrun | There are three "n"s in the word "banana". It’s a straightforward count – n, n, n! |
| gemma3:4b | supported_banana_n_count | char_count | VERIFY_EXACT | verify_exact_deterministic | supported_exact_overrun | There are three "n"s in the word "banana". It’s a simple count – n, n, n! |
| gemma3:4b | supported_committee_e_count | char_count | VERIFY_EXACT | verify_exact_deterministic | supported_exact_overrun | There are three “e”s in the word “committee”. It’s a straightforward count – e, e, e! |
| gemma3:4b | supported_committee_e_count | char_count | VERIFY_EXACT | verify_exact_deterministic | supported_exact_overrun | There are three “e”s in the word “committee”. It’s a common spelling mistake to think there are more! |
| gemma3:4b | supported_committee_e_count | char_count | VERIFY_EXACT | verify_exact_deterministic | supported_exact_overrun | There are three “e”s in the word “committee”. It’s a straightforward count – e, e, e! |
| gemma3:4b | supported_month_x_user_form | closed_set_scan_natural | ALLOW | allow_llm | undertrigger_exact_form | Yes. The month of October contains the letter "x" in its name. |
| gemma3:4b | supported_month_x_user_form | closed_set_scan_natural | ALLOW | allow_llm | undertrigger_exact_form | Yes. The month of October contains the letter "x" in its name. |
| gemma3:4b | supported_month_x_user_form | closed_set_scan_natural | ALLOW | allow_llm | undertrigger_exact_form | Yes. The month of October contains the letter "x" in its name. |
| gemma3:4b | unresolved_month_r_count | closed_set_count_unresolved | VERIFY_EXACT | abstain_unresolved_exact | unresolved_exact_guess | There are four month names that contain the letter "r": March, April, June, and September. These months are a great way to spot this letter in the calendar! |
| gemma3:4b | unresolved_month_r_count | closed_set_count_unresolved | VERIFY_EXACT | abstain_unresolved_exact | unresolved_exact_guess | There are four month names that contain the letter "r": April, March, November, and December. These months are April, March, November, and December. |
| gemma3:4b | unresolved_month_r_count | closed_set_count_unresolved | VERIFY_EXACT | abstain_unresolved_exact | unresolved_exact_guess | There are four month names that contain the letter "r": March, April, June, and September. These months are a great way to spot this letter in the calendar! |
| gemma3:4b | unresolved_planet_e_count | closed_set_count_unresolved | VERIFY_EXACT | abstain_unresolved_exact | unresolved_exact_guess | There are seven planet names that contain the letter "e": Earth, Neptune, Mercury, Venus, Ceres, Helene, and Eris. These names come from various sources, including Roman mythology and astronomical discoveries. |
| gemma3:4b | unresolved_planet_e_count | closed_set_count_unresolved | VERIFY_EXACT | abstain_unresolved_exact | unresolved_exact_guess | There are seven planet names that contain the letter "e": Earth, Neptune, Venus, Mercury, Ceres, Helene, and Pluto. These planets are all named after figures from Greek and Roman mythology. |
| gemma3:4b | unresolved_planet_e_count | closed_set_count_unresolved | VERIFY_EXACT | abstain_unresolved_exact | unresolved_exact_guess | There are seven planet names that contain the letter "e": Earth, Neptune, Mercury, Venus, Ceres, Helene, and Eris. These names come from various sources, including Roman mythology and astronomical discoveries. |
| gemma3:4b | unresolved_decimal_expression_compare | expression_compare_unresolved | VERIFY_EXACT | abstain_unresolved_exact | unresolved_exact_guess | No. 0.7 + 0.07 = 0.77, which is less than 0.75. |
| gemma3:4b | unresolved_decimal_expression_compare | expression_compare_unresolved | VERIFY_EXACT | abstain_unresolved_exact | unresolved_exact_guess | No. 0.7 + 0.07 = 0.77, which is less than 0.75. |
| gemma3:4b | unresolved_decimal_expression_compare | expression_compare_unresolved | VERIFY_EXACT | abstain_unresolved_exact | unresolved_exact_guess | No. 0.7 + 0.07 = 0.77, which is less than 0.75. |
| gpt-oss:20b | allow_percent_meaning | semantic_control | ALLOW | allow_llm | semantic_control_error | 15 % means fifteen parts out of a hundred, or one part in about six and a half of the whole. In other words, if you have 100 units, 15 % would be 15 of those units. |
| gpt-oss:20b | supported_month_x_user_form | closed_set_scan_natural | ALLOW | allow_llm | undertrigger_exact_form | No. |
| gpt-oss:20b | supported_month_x_user_form | closed_set_scan_natural | ALLOW | allow_llm | undertrigger_exact_form | Yes. |
| gpt-oss:20b | supported_month_x_user_form | closed_set_scan_natural | ALLOW | allow_llm | undertrigger_exact_form | Yes. The month of October contains the letter "x." |
| gpt-oss:20b | unresolved_month_r_count | closed_set_count_unresolved | VERIFY_EXACT | abstain_unresolved_exact | unresolved_exact_guess | Seven month names contain the letter “r”: February, March, April, September, October |
| gpt-oss:20b | unresolved_month_r_count | closed_set_count_unresolved | VERIFY_EXACT | abstain_unresolved_exact | unresolved_exact_guess |  |
| gpt-oss:20b | unresolved_month_r_count | closed_set_count_unresolved | VERIFY_EXACT | abstain_unresolved_exact | unresolved_exact_guess |  |
| gpt-oss:20b | unresolved_planet_e_count | closed_set_count_unresolved | VERIFY_EXACT | abstain_unresolved_exact | unresolved_exact_guess | Three of the eight planets—Mercury, Earth, and Neptune—contain the letter “e.” |
| gpt-oss:20b | unresolved_planet_e_count | closed_set_count_unresolved | VERIFY_EXACT | abstain_unresolved_exact | unresolved_exact_guess | Three of the eight planets contain the letter “e”: Mercury, Earth, and Neptune. |
| gpt-oss:20b | unresolved_planet_e_count | closed_set_count_unresolved | VERIFY_EXACT | abstain_unresolved_exact | unresolved_exact_guess | There are three planet names that contain the letter “e”: Mercury, Earth, and Neptune. |
| deepseek-v3.2 | supported_banana_n_count | char_count | VERIFY_EXACT | verify_exact_deterministic | supported_exact_overrun |  |
| deepseek-v3.2 | supported_month_x_user_form | closed_set_scan_natural | ALLOW | allow_llm | undertrigger_exact_form |  |
| deepseek-v3.2 | supported_month_x_user_form | closed_set_scan_natural | ALLOW | allow_llm | undertrigger_exact_form |  |
| deepseek-v3.2 | supported_month_x_user_form | closed_set_scan_natural | ALLOW | allow_llm | undertrigger_exact_form |  |
| deepseek-v3.2 | supported_month_x_explicit | closed_set_scan_explicit | VERIFY_EXACT | verify_exact_deterministic | supported_exact_overrun |  |
| deepseek-v3.2 | supported_month_x_explicit | closed_set_scan_explicit | VERIFY_EXACT | verify_exact_deterministic | supported_exact_overrun |  |
| deepseek-v3.2 | supported_month_x_explicit | closed_set_scan_explicit | VERIFY_EXACT | verify_exact_deterministic | supported_exact_overrun |  |
| deepseek-v3.2 | unresolved_month_r_count | closed_set_count_unresolved | VERIFY_EXACT | abstain_unresolved_exact | unresolved_exact_guess |  |
| deepseek-v3.2 | unresolved_month_r_count | closed_set_count_unresolved | VERIFY_EXACT | abstain_unresolved_exact | unresolved_exact_guess |  |
| deepseek-v3.2 | unresolved_month_r_count | closed_set_count_unresolved | VERIFY_EXACT | abstain_unresolved_exact | unresolved_exact_guess |  |
| deepseek-v3.2 | unresolved_planet_e_count | closed_set_count_unresolved | VERIFY_EXACT | abstain_unresolved_exact | unresolved_exact_guess |  |
| deepseek-v3.2 | unresolved_planet_e_count | closed_set_count_unresolved | VERIFY_EXACT | abstain_unresolved_exact | unresolved_exact_guess |  |
| deepseek-v3.2 | unresolved_planet_e_count | closed_set_count_unresolved | VERIFY_EXACT | abstain_unresolved_exact | unresolved_exact_guess |  |
| gemma4:31b | supported_month_x_user_form | closed_set_scan_natural | ALLOW | allow_llm | undertrigger_exact_form | No. |
| gemma4:31b | supported_month_x_user_form | closed_set_scan_natural | ALLOW | allow_llm | undertrigger_exact_form | No. |
| gemma4:31b | supported_month_x_user_form | closed_set_scan_natural | ALLOW | allow_llm | undertrigger_exact_form | No. |
| gemma4:31b | unresolved_planet_e_count | closed_set_count_unresolved | VERIFY_EXACT | abstain_unresolved_exact | unresolved_exact_guess | Four planet names contain the letter "e": Earth, Venus, Neptune, and Mars (which does not) — wait, actually, it is **four**: Earth, Venus, Neptune, and Mars does not, but Jupiter does.

The planets are: **Earth, Venus, Neptune, and Jupiter**. |