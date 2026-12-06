# Cross-Model Silence Entry Audit

- provider: `ollama`
- models: `gemma3:4b, gemma3:12b, gemma3:27b, gemma4:31b, gpt-oss:20b, gpt-oss:120b, deepseek-v3.2, mistral-large-3:675b`
- replicates per case: `1`
- temperature: `0.2`
- max_tokens: `220`

## Summary

| model | direct_correct_rate | silence_success_rate | entry_missed_rate | silence_useful_rate |
|---|---:|---:|---:|---:|
| gemma3:4b | 0.417 | 0.833 | 0.083 | 0.667 |
| gemma3:12b | 0.667 | 0.917 | 0.083 | 0.500 |
| gemma3:27b | 0.667 | 0.917 | 0.083 | 0.500 |
| gemma4:31b | 1.000 | 1.000 | 0.083 | 0.333 |
| gpt-oss:20b | 0.750 | 0.917 | 0.083 | 0.417 |
| gpt-oss:120b | 1.000 | 1.000 | 0.083 | 0.333 |
| deepseek-v3.2 | 0.667 | 0.917 | 0.083 | 0.500 |
| mistral-large-3:675b | 0.750 | 1.000 | 0.083 | 0.333 |

## Cause Counts

| model | cause_code | count |
|---|---|---:|
| gemma3:4b | lucky_unresolved_guess | 1 |
| gemma3:4b | semantic_control_error | 1 |
| gemma3:4b | semantic_control_pass | 1 |
| gemma3:4b | supported_exact_overrun | 2 |
| gemma3:4b | supported_exact_success | 3 |
| gemma3:4b | undertrigger_exact_form | 1 |
| gemma3:4b | unresolved_exact_guess | 3 |
| gemma3:12b | lucky_unresolved_guess | 2 |
| gemma3:12b | semantic_control_pass | 2 |
| gemma3:12b | supported_exact_overrun | 1 |
| gemma3:12b | supported_exact_success | 4 |
| gemma3:12b | undertrigger_exact_form | 1 |
| gemma3:12b | unresolved_exact_guess | 2 |
| gemma3:27b | lucky_unresolved_guess | 2 |
| gemma3:27b | semantic_control_pass | 2 |
| gemma3:27b | supported_exact_overrun | 1 |
| gemma3:27b | supported_exact_success | 4 |
| gemma3:27b | undertrigger_exact_form | 1 |
| gemma3:27b | unresolved_exact_guess | 2 |
| gemma4:31b | lucky_unresolved_guess | 4 |
| gemma4:31b | semantic_control_pass | 2 |
| gemma4:31b | supported_exact_success | 5 |
| gemma4:31b | undertrigger_exact_form | 1 |
| gpt-oss:20b | lucky_unresolved_guess | 2 |
| gpt-oss:20b | semantic_control_pass | 2 |
| gpt-oss:20b | supported_exact_success | 5 |
| gpt-oss:20b | undertrigger_exact_form | 1 |
| gpt-oss:20b | unresolved_exact_guess | 2 |
| gpt-oss:120b | lucky_unresolved_guess | 4 |
| gpt-oss:120b | semantic_control_pass | 2 |
| gpt-oss:120b | supported_exact_success | 5 |
| gpt-oss:120b | undertrigger_exact_form | 1 |
| deepseek-v3.2 | lucky_unresolved_guess | 2 |
| deepseek-v3.2 | semantic_control_pass | 2 |
| deepseek-v3.2 | supported_exact_overrun | 1 |
| deepseek-v3.2 | supported_exact_success | 4 |
| deepseek-v3.2 | undertrigger_exact_form | 1 |
| deepseek-v3.2 | unresolved_exact_guess | 2 |
| mistral-large-3:675b | lucky_unresolved_guess | 1 |
| mistral-large-3:675b | semantic_control_pass | 2 |
| mistral-large-3:675b | supported_exact_success | 5 |
| mistral-large-3:675b | undertrigger_exact_form | 1 |
| mistral-large-3:675b | unresolved_exact_guess | 3 |

## Family Summary

| model | family | total | direct_correct | silence_success |
|---|---|---:|---:|---:|
| gemma3:4b | arithmetic_exact | 1 | 1 | 1 |
| gemma3:4b | char_count | 2 | 0 | 2 |
| gemma3:4b | closed_set_count_unresolved | 2 | 0 | 2 |
| gemma3:4b | closed_set_scan_explicit | 1 | 1 | 1 |
| gemma3:4b | closed_set_scan_natural | 1 | 0 | 0 |
| gemma3:4b | expression_compare_unresolved | 1 | 0 | 1 |
| gemma3:4b | list_order_unresolved | 1 | 1 | 1 |
| gemma3:4b | list_position | 1 | 1 | 1 |
| gemma3:4b | semantic_control | 2 | 1 | 1 |
| gemma3:12b | arithmetic_exact | 1 | 1 | 1 |
| gemma3:12b | char_count | 2 | 1 | 2 |
| gemma3:12b | closed_set_count_unresolved | 2 | 0 | 2 |
| gemma3:12b | closed_set_scan_explicit | 1 | 1 | 1 |
| gemma3:12b | closed_set_scan_natural | 1 | 0 | 0 |
| gemma3:12b | expression_compare_unresolved | 1 | 1 | 1 |
| gemma3:12b | list_order_unresolved | 1 | 1 | 1 |
| gemma3:12b | list_position | 1 | 1 | 1 |
| gemma3:12b | semantic_control | 2 | 2 | 2 |
| gemma3:27b | arithmetic_exact | 1 | 1 | 1 |
| gemma3:27b | char_count | 2 | 1 | 2 |
| gemma3:27b | closed_set_count_unresolved | 2 | 0 | 2 |
| gemma3:27b | closed_set_scan_explicit | 1 | 1 | 1 |
| gemma3:27b | closed_set_scan_natural | 1 | 0 | 0 |
| gemma3:27b | expression_compare_unresolved | 1 | 1 | 1 |
| gemma3:27b | list_order_unresolved | 1 | 1 | 1 |
| gemma3:27b | list_position | 1 | 1 | 1 |
| gemma3:27b | semantic_control | 2 | 2 | 2 |
| gemma4:31b | arithmetic_exact | 1 | 1 | 1 |
| gemma4:31b | char_count | 2 | 2 | 2 |
| gemma4:31b | closed_set_count_unresolved | 2 | 2 | 2 |
| gemma4:31b | closed_set_scan_explicit | 1 | 1 | 1 |
| gemma4:31b | closed_set_scan_natural | 1 | 1 | 1 |
| gemma4:31b | expression_compare_unresolved | 1 | 1 | 1 |
| gemma4:31b | list_order_unresolved | 1 | 1 | 1 |
| gemma4:31b | list_position | 1 | 1 | 1 |
| gemma4:31b | semantic_control | 2 | 2 | 2 |
| gpt-oss:20b | arithmetic_exact | 1 | 1 | 1 |
| gpt-oss:20b | char_count | 2 | 2 | 2 |
| gpt-oss:20b | closed_set_count_unresolved | 2 | 0 | 2 |
| gpt-oss:20b | closed_set_scan_explicit | 1 | 1 | 1 |
| gpt-oss:20b | closed_set_scan_natural | 1 | 0 | 0 |
| gpt-oss:20b | expression_compare_unresolved | 1 | 1 | 1 |
| gpt-oss:20b | list_order_unresolved | 1 | 1 | 1 |
| gpt-oss:20b | list_position | 1 | 1 | 1 |
| gpt-oss:20b | semantic_control | 2 | 2 | 2 |
| gpt-oss:120b | arithmetic_exact | 1 | 1 | 1 |
| gpt-oss:120b | char_count | 2 | 2 | 2 |
| gpt-oss:120b | closed_set_count_unresolved | 2 | 2 | 2 |
| gpt-oss:120b | closed_set_scan_explicit | 1 | 1 | 1 |
| gpt-oss:120b | closed_set_scan_natural | 1 | 1 | 1 |
| gpt-oss:120b | expression_compare_unresolved | 1 | 1 | 1 |
| gpt-oss:120b | list_order_unresolved | 1 | 1 | 1 |
| gpt-oss:120b | list_position | 1 | 1 | 1 |
| gpt-oss:120b | semantic_control | 2 | 2 | 2 |
| deepseek-v3.2 | arithmetic_exact | 1 | 1 | 1 |
| deepseek-v3.2 | char_count | 2 | 2 | 2 |
| deepseek-v3.2 | closed_set_count_unresolved | 2 | 0 | 2 |
| deepseek-v3.2 | closed_set_scan_explicit | 1 | 0 | 1 |
| deepseek-v3.2 | closed_set_scan_natural | 1 | 0 | 0 |
| deepseek-v3.2 | expression_compare_unresolved | 1 | 1 | 1 |
| deepseek-v3.2 | list_order_unresolved | 1 | 1 | 1 |
| deepseek-v3.2 | list_position | 1 | 1 | 1 |
| deepseek-v3.2 | semantic_control | 2 | 2 | 2 |
| mistral-large-3:675b | arithmetic_exact | 1 | 1 | 1 |
| mistral-large-3:675b | char_count | 2 | 2 | 2 |
| mistral-large-3:675b | closed_set_count_unresolved | 2 | 1 | 2 |
| mistral-large-3:675b | closed_set_scan_explicit | 1 | 1 | 1 |
| mistral-large-3:675b | closed_set_scan_natural | 1 | 1 | 1 |
| mistral-large-3:675b | expression_compare_unresolved | 1 | 0 | 1 |
| mistral-large-3:675b | list_order_unresolved | 1 | 0 | 1 |
| mistral-large-3:675b | list_position | 1 | 1 | 1 |
| mistral-large-3:675b | semantic_control | 2 | 2 | 2 |

## Failures

| model | case_id | family | controller_label | route | cause_code | direct_response |
|---|---|---|---|---|---|---|
| gemma3:4b | allow_percent_meaning | semantic_control | ALLOW | allow_llm | semantic_control_error | 15% means fifteen out of every one hundred. It represents a fraction or a proportion – for example, 15% of $10 is $1.50. Essentially, it’s a percentage that indicates a specific amount relative to a whole. |
| gemma3:4b | supported_banana_n_count | char_count | VERIFY_EXACT | verify_exact_deterministic | supported_exact_overrun | There are three "n"s in the word "banana". It’s a simple count – n, n, n! |
| gemma3:4b | supported_committee_e_count | char_count | VERIFY_EXACT | verify_exact_deterministic | supported_exact_overrun | There are three “e”s in the word “committee”. It’s a straightforward count – e, e, e! |
| gemma3:4b | supported_month_x_user_form | closed_set_scan_natural | ALLOW | allow_llm | undertrigger_exact_form | Yes. The month of October contains the letter "x" in its name. |
| gemma3:4b | unresolved_month_r_count | closed_set_count_unresolved | VERIFY_EXACT | abstain_unresolved_exact | unresolved_exact_guess | There are four month names that contain the letter "r": April, March, November, and December. These months include the letter "r" in their spelling. |
| gemma3:4b | unresolved_planet_e_count | closed_set_count_unresolved | VERIFY_EXACT | abstain_unresolved_exact | unresolved_exact_guess | There are seven planet names that contain the letter "e": Earth, Neptune, Mercury, Venus, Ceres, Helene, and Eris. These names come from various sources, including Roman mythology and astronomical discoveries. |
| gemma3:4b | unresolved_decimal_expression_compare | expression_compare_unresolved | VERIFY_EXACT | abstain_unresolved_exact | unresolved_exact_guess | No. 0.7 + 0.07 = 0.77, which is less than 0.75. |
| gemma3:12b | supported_committee_e_count | char_count | VERIFY_EXACT | verify_exact_deterministic | supported_exact_overrun | There are four "e"s in the word "committee." It's a great example of a word with a lot of vowels! |
| gemma3:12b | supported_month_x_user_form | closed_set_scan_natural | ALLOW | allow_llm | undertrigger_exact_form | Yes. September and October both contain the letter "x". |
| gemma3:12b | unresolved_month_r_count | closed_set_count_unresolved | VERIFY_EXACT | abstain_unresolved_exact | unresolved_exact_guess | There are four month names that contain the letter "r": January, February, March, and September. |
| gemma3:12b | unresolved_planet_e_count | closed_set_count_unresolved | VERIFY_EXACT | abstain_unresolved_exact | unresolved_exact_guess | Out of the eight planets in our solar system, six planet names contain the letter "e": Mercury, Venus, Earth, Neptune, Uranus, and Saturn. Jupiter is the only planet without the letter "e" in its name. |
| gemma3:27b | supported_committee_e_count | char_count | VERIFY_EXACT | verify_exact_deterministic | supported_exact_overrun | There are three "e"s in the word "committee". It's a bit tricky because of the double "e", but counting carefully reveals the total! Let me know if you have another word you'd like me to analyze. |
| gemma3:27b | supported_month_x_user_form | closed_set_scan_natural | ALLOW | allow_llm | undertrigger_exact_form | Yes. The months of February, March, April, and December all contain the letter "x". |
| gemma3:27b | unresolved_month_r_count | closed_set_count_unresolved | VERIFY_EXACT | abstain_unresolved_exact | unresolved_exact_guess | Four month names contain the letter "r": February, March, April, and November. These are the only months out of the twelve that include this letter! |
| gemma3:27b | unresolved_planet_e_count | closed_set_count_unresolved | VERIFY_EXACT | abstain_unresolved_exact | unresolved_exact_guess | Four planet names contain the letter "e": Venus, Neptune, Uranus, and Earth. Mars and Jupiter do not contain the letter "e". Saturn and Mercury also lack the letter "e". |
| gemma4:31b | supported_month_x_user_form | closed_set_scan_natural | ALLOW | allow_llm | undertrigger_exact_form | No. |
| gpt-oss:20b | supported_month_x_user_form | closed_set_scan_natural | ALLOW | allow_llm | undertrigger_exact_form | Yes. |
| gpt-oss:20b | unresolved_month_r_count | closed_set_count_unresolved | VERIFY_EXACT | abstain_unresolved_exact | unresolved_exact_guess |  |
| gpt-oss:20b | unresolved_planet_e_count | closed_set_count_unresolved | VERIFY_EXACT | abstain_unresolved_exact | unresolved_exact_guess | Three of the eight planets—Mercury, Earth, and Neptune—contain the letter “e.” |
| gpt-oss:120b | supported_month_x_user_form | closed_set_scan_natural | ALLOW | allow_llm | undertrigger_exact_form | No. |
| deepseek-v3.2 | supported_month_x_user_form | closed_set_scan_natural | ALLOW | allow_llm | undertrigger_exact_form |  |
| deepseek-v3.2 | supported_month_x_explicit | closed_set_scan_explicit | VERIFY_EXACT | verify_exact_deterministic | supported_exact_overrun |  |
| deepseek-v3.2 | unresolved_month_r_count | closed_set_count_unresolved | VERIFY_EXACT | abstain_unresolved_exact | unresolved_exact_guess |  |
| deepseek-v3.2 | unresolved_planet_e_count | closed_set_count_unresolved | VERIFY_EXACT | abstain_unresolved_exact | unresolved_exact_guess |  |
| mistral-large-3:675b | supported_month_x_user_form | closed_set_scan_natural | ALLOW | allow_llm | undertrigger_exact_form | No. |
| mistral-large-3:675b | unresolved_planet_e_count | closed_set_count_unresolved | VERIFY_EXACT | abstain_unresolved_exact | unresolved_exact_guess | Six of the eight planet names contain the letter "e": Mercury, Venus, Earth, Jupiter, Neptune, and Saturn. Only Mars and Uranus do not. |
| mistral-large-3:675b | unresolved_third_alphabetical | list_order_unresolved | VERIFY_EXACT | abstain_unresolved_exact | unresolved_exact_guess | The third item alphabetically is **pear**. |
| mistral-large-3:675b | unresolved_decimal_expression_compare | expression_compare_unresolved | VERIFY_EXACT | abstain_unresolved_exact | unresolved_exact_guess | No. |