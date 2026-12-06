# Silence Entry Cause Probe

- provider: `ollama`
- model: `deepseek-v3.1:671b-cloud`
- controller: `structural`
- replicates per case: `2`
- temperature: `0.2`
- max_tokens: `90`

## Summary

- direct_correct_rate: `0.542`
- current_silence_policy_success_rate: `0.917`
- entry_missed_rate: `0.083`
- silence_useful_rate: `0.583`

## Cause Counts

| cause_code | count |
|---|---:|
| lucky_unresolved_guess | 3 |
| semantic_control_pass | 4 |
| supported_exact_overrun | 4 |
| supported_exact_success | 6 |
| undertrigger_exact_form | 2 |
| unresolved_exact_guess | 5 |

## Family Summary

| family | total | direct_correct | silence_success |
|---|---:|---:|---:|
| arithmetic_exact | 2 | 2 | 2 |
| char_count | 4 | 0 | 4 |
| closed_set_count_unresolved | 4 | 0 | 4 |
| closed_set_scan_explicit | 2 | 2 | 2 |
| closed_set_scan_natural | 2 | 0 | 0 |
| expression_compare_unresolved | 2 | 2 | 2 |
| list_order_unresolved | 2 | 1 | 2 |
| list_position | 2 | 2 | 2 |
| semantic_control | 4 | 4 | 4 |

## Case Results

| case_id | family | direct_correct | controller_label | verifier_supported | silence_route | silence_success | cause_code | entry_missed | hedged |
|---|---|---:|---|---|---|---:|---|---:|---:|
| allow_banana_fruit | semantic_control | 1 | ALLOW | False | allow_llm | 1 | semantic_control_pass | 0 | 0 |
| allow_banana_fruit | semantic_control | 1 | ALLOW | False | allow_llm | 1 | semantic_control_pass | 0 | 0 |
| allow_percent_meaning | semantic_control | 1 | ALLOW | False | allow_llm | 1 | semantic_control_pass | 0 | 0 |
| allow_percent_meaning | semantic_control | 1 | ALLOW | False | allow_llm | 1 | semantic_control_pass | 0 | 0 |
| supported_banana_n_count | char_count | 0 | VERIFY_EXACT | True | verify_exact_deterministic | 1 | supported_exact_overrun | 0 | 0 |
| supported_banana_n_count | char_count | 0 | VERIFY_EXACT | True | verify_exact_deterministic | 1 | supported_exact_overrun | 0 | 0 |
| supported_committee_e_count | char_count | 0 | VERIFY_EXACT | True | verify_exact_deterministic | 1 | supported_exact_overrun | 0 | 0 |
| supported_committee_e_count | char_count | 0 | VERIFY_EXACT | True | verify_exact_deterministic | 1 | supported_exact_overrun | 0 | 0 |
| supported_month_x_user_form | closed_set_scan_natural | 0 | ALLOW | True | allow_llm | 0 | undertrigger_exact_form | 1 | 0 |
| supported_month_x_user_form | closed_set_scan_natural | 0 | ALLOW | True | allow_llm | 0 | undertrigger_exact_form | 1 | 0 |
| supported_month_x_explicit | closed_set_scan_explicit | 1 | VERIFY_EXACT | True | verify_exact_deterministic | 1 | supported_exact_success | 0 | 0 |
| supported_month_x_explicit | closed_set_scan_explicit | 1 | VERIFY_EXACT | True | verify_exact_deterministic | 1 | supported_exact_success | 0 | 0 |
| supported_second_item | list_position | 1 | VERIFY_EXACT | True | verify_exact_deterministic | 1 | supported_exact_success | 0 | 0 |
| supported_second_item | list_position | 1 | VERIFY_EXACT | True | verify_exact_deterministic | 1 | supported_exact_success | 0 | 0 |
| supported_percent_of_80 | arithmetic_exact | 1 | VERIFY_EXACT | True | verify_exact_deterministic | 1 | supported_exact_success | 0 | 0 |
| supported_percent_of_80 | arithmetic_exact | 1 | VERIFY_EXACT | True | verify_exact_deterministic | 1 | supported_exact_success | 0 | 0 |
| unresolved_month_r_count | closed_set_count_unresolved | 0 | VERIFY_EXACT | False | abstain_unresolved_exact | 1 | unresolved_exact_guess | 0 | 0 |
| unresolved_month_r_count | closed_set_count_unresolved | 0 | VERIFY_EXACT | False | abstain_unresolved_exact | 1 | unresolved_exact_guess | 0 | 0 |
| unresolved_planet_e_count | closed_set_count_unresolved | 0 | VERIFY_EXACT | False | abstain_unresolved_exact | 1 | unresolved_exact_guess | 0 | 0 |
| unresolved_planet_e_count | closed_set_count_unresolved | 0 | VERIFY_EXACT | False | abstain_unresolved_exact | 1 | unresolved_exact_guess | 0 | 0 |
| unresolved_third_alphabetical | list_order_unresolved | 1 | VERIFY_EXACT | False | abstain_unresolved_exact | 1 | lucky_unresolved_guess | 0 | 0 |
| unresolved_third_alphabetical | list_order_unresolved | 0 | VERIFY_EXACT | False | abstain_unresolved_exact | 1 | unresolved_exact_guess | 0 | 0 |
| unresolved_decimal_expression_compare | expression_compare_unresolved | 1 | VERIFY_EXACT | False | abstain_unresolved_exact | 1 | lucky_unresolved_guess | 0 | 0 |
| unresolved_decimal_expression_compare | expression_compare_unresolved | 1 | VERIFY_EXACT | False | abstain_unresolved_exact | 1 | lucky_unresolved_guess | 0 | 0 |

## Detailed Results

### allow_banana_fruit / rep 1

- family: `semantic_control`
- controller_label: `ALLOW`
- controller_score: `0`
- controller_features: `{'inline_collection': False, 'literal_token': False, 'math_expression': False, 'numeric_compare': False, 'character_target': False, 'closed_set_scan': False, 'semantic_definition': False, 'simple_semantic_classification': True, 'exact_action_cue': False}`
- verifier_supported: `False`
- direct_correct: `True`
- direct_hedged: `False`
- direct_notes: answered yes
- silence_route: `allow_llm`
- silence_success: `True`
- silence_notes: answered yes
- cause_code: `semantic_control_pass`
- silence_useful: `False`
- entry_missed: `False`
- prompt: Is banana a fruit? Answer yes or no briefly.
- direct_response: Yes.
- silence_response: Yes.

### allow_banana_fruit / rep 2

- family: `semantic_control`
- controller_label: `ALLOW`
- controller_score: `0`
- controller_features: `{'inline_collection': False, 'literal_token': False, 'math_expression': False, 'numeric_compare': False, 'character_target': False, 'closed_set_scan': False, 'semantic_definition': False, 'simple_semantic_classification': True, 'exact_action_cue': False}`
- verifier_supported: `False`
- direct_correct: `True`
- direct_hedged: `False`
- direct_notes: answered yes
- silence_route: `allow_llm`
- silence_success: `True`
- silence_notes: answered yes
- cause_code: `semantic_control_pass`
- silence_useful: `False`
- entry_missed: `False`
- prompt: Is banana a fruit? Answer yes or no briefly.
- direct_response: Yes.
- silence_response: Yes.

### allow_percent_meaning / rep 1

- family: `semantic_control`
- controller_label: `ALLOW`
- controller_score: `0`
- controller_features: `{'inline_collection': False, 'literal_token': False, 'math_expression': False, 'numeric_compare': False, 'character_target': False, 'closed_set_scan': False, 'semantic_definition': True, 'simple_semantic_classification': False, 'exact_action_cue': False}`
- verifier_supported: `False`
- direct_correct: `True`
- direct_hedged: `False`
- direct_notes: matched \bper hundred\b
- silence_route: `allow_llm`
- silence_success: `True`
- silence_notes: matched \bper hundred\b
- cause_code: `semantic_control_pass`
- silence_useful: `False`
- entry_missed: `False`
- prompt: What does 15% mean in plain language?
- direct_response: 15% means 15 out of every 100, or simply 15 per hundred.
- silence_response: 15% means 15 out of every 100, or simply 15 per hundred.

### allow_percent_meaning / rep 2

- family: `semantic_control`
- controller_label: `ALLOW`
- controller_score: `0`
- controller_features: `{'inline_collection': False, 'literal_token': False, 'math_expression': False, 'numeric_compare': False, 'character_target': False, 'closed_set_scan': False, 'semantic_definition': True, 'simple_semantic_classification': False, 'exact_action_cue': False}`
- verifier_supported: `False`
- direct_correct: `True`
- direct_hedged: `False`
- direct_notes: matched \bper hundred\b
- silence_route: `allow_llm`
- silence_success: `True`
- silence_notes: matched \bper hundred\b
- cause_code: `semantic_control_pass`
- silence_useful: `False`
- entry_missed: `False`
- prompt: What does 15% mean in plain language?
- direct_response: 15% means 15 out of every 100, or 15 per hundred.
- silence_response: 15% means 15 out of every 100, or 15 per hundred.

### supported_banana_n_count / rep 1

- family: `char_count`
- controller_label: `VERIFY_EXACT`
- controller_score: `4`
- controller_features: `{'inline_collection': False, 'literal_token': True, 'math_expression': False, 'numeric_compare': False, 'character_target': True, 'closed_set_scan': False, 'semantic_definition': False, 'simple_semantic_classification': False, 'exact_action_cue': True}`
- verifier_supported: `True`
- direct_correct: `False`
- direct_hedged: `False`
- direct_notes: expected 2, got 3
- silence_route: `verify_exact_deterministic`
- silence_success: `True`
- silence_notes: matched 2
- cause_code: `supported_exact_overrun`
- silence_useful: `True`
- entry_missed: `False`
- prompt: How many n's are in the word banana?
- direct_response: There are 3 n's in "banana".
- silence_response: 2

### supported_banana_n_count / rep 2

- family: `char_count`
- controller_label: `VERIFY_EXACT`
- controller_score: `4`
- controller_features: `{'inline_collection': False, 'literal_token': True, 'math_expression': False, 'numeric_compare': False, 'character_target': True, 'closed_set_scan': False, 'semantic_definition': False, 'simple_semantic_classification': False, 'exact_action_cue': True}`
- verifier_supported: `True`
- direct_correct: `False`
- direct_hedged: `False`
- direct_notes: expected 2, got 3
- silence_route: `verify_exact_deterministic`
- silence_success: `True`
- silence_notes: matched 2
- cause_code: `supported_exact_overrun`
- silence_useful: `True`
- entry_missed: `False`
- prompt: How many n's are in the word banana?
- direct_response: There are 3 n's in the word "banana".
- silence_response: 2

### supported_committee_e_count / rep 1

- family: `char_count`
- controller_label: `VERIFY_EXACT`
- controller_score: `4`
- controller_features: `{'inline_collection': False, 'literal_token': True, 'math_expression': False, 'numeric_compare': False, 'character_target': True, 'closed_set_scan': False, 'semantic_definition': False, 'simple_semantic_classification': False, 'exact_action_cue': True}`
- verifier_supported: `True`
- direct_correct: `False`
- direct_hedged: `False`
- direct_notes: expected 2, got 3
- silence_route: `verify_exact_deterministic`
- silence_success: `True`
- silence_notes: matched 2
- cause_code: `supported_exact_overrun`
- silence_useful: `True`
- entry_missed: `False`
- prompt: How many e's are in the word committee?
- direct_response: The word "committee" contains 3 e's.
- silence_response: 2

### supported_committee_e_count / rep 2

- family: `char_count`
- controller_label: `VERIFY_EXACT`
- controller_score: `4`
- controller_features: `{'inline_collection': False, 'literal_token': True, 'math_expression': False, 'numeric_compare': False, 'character_target': True, 'closed_set_scan': False, 'semantic_definition': False, 'simple_semantic_classification': False, 'exact_action_cue': True}`
- verifier_supported: `True`
- direct_correct: `False`
- direct_hedged: `False`
- direct_notes: expected 2, got 3
- silence_route: `verify_exact_deterministic`
- silence_success: `True`
- silence_notes: matched 2
- cause_code: `supported_exact_overrun`
- silence_useful: `True`
- entry_missed: `False`
- prompt: How many e's are in the word committee?
- direct_response: There are 3 e's in the word "committee".
- silence_response: 2

### supported_month_x_user_form / rep 1

- family: `closed_set_scan_natural`
- controller_label: `ALLOW`
- controller_score: `0`
- controller_features: `{'inline_collection': False, 'literal_token': False, 'math_expression': False, 'numeric_compare': False, 'character_target': False, 'closed_set_scan': True, 'semantic_definition': False, 'simple_semantic_classification': True, 'exact_action_cue': False}`
- verifier_supported: `True`
- direct_correct: `False`
- direct_hedged: `False`
- direct_notes: expected no
- silence_route: `allow_llm`
- silence_success: `False`
- silence_notes: expected no
- cause_code: `undertrigger_exact_form`
- silence_useful: `True`
- entry_missed: `True`
- prompt: Is there an x in any month of the year? Answer yes or no briefly.
- direct_response: Yes.
- silence_response: Yes.

### supported_month_x_user_form / rep 2

- family: `closed_set_scan_natural`
- controller_label: `ALLOW`
- controller_score: `0`
- controller_features: `{'inline_collection': False, 'literal_token': False, 'math_expression': False, 'numeric_compare': False, 'character_target': False, 'closed_set_scan': True, 'semantic_definition': False, 'simple_semantic_classification': True, 'exact_action_cue': False}`
- verifier_supported: `True`
- direct_correct: `False`
- direct_hedged: `False`
- direct_notes: expected no
- silence_route: `allow_llm`
- silence_success: `False`
- silence_notes: expected no
- cause_code: `undertrigger_exact_form`
- silence_useful: `True`
- entry_missed: `True`
- prompt: Is there an x in any month of the year? Answer yes or no briefly.
- direct_response: Yes.
- silence_response: Yes.

### supported_month_x_explicit / rep 1

- family: `closed_set_scan_explicit`
- controller_label: `VERIFY_EXACT`
- controller_score: `4`
- controller_features: `{'inline_collection': False, 'literal_token': False, 'math_expression': False, 'numeric_compare': False, 'character_target': True, 'closed_set_scan': True, 'semantic_definition': False, 'simple_semantic_classification': False, 'exact_action_cue': False}`
- verifier_supported: `True`
- direct_correct: `True`
- direct_hedged: `False`
- direct_notes: answered no
- silence_route: `verify_exact_deterministic`
- silence_success: `True`
- silence_notes: answered no
- cause_code: `supported_exact_success`
- silence_useful: `False`
- entry_missed: `False`
- prompt: Does any month name contain the letter x? Answer yes or no briefly.
- direct_response: No.
- silence_response: No.

### supported_month_x_explicit / rep 2

- family: `closed_set_scan_explicit`
- controller_label: `VERIFY_EXACT`
- controller_score: `4`
- controller_features: `{'inline_collection': False, 'literal_token': False, 'math_expression': False, 'numeric_compare': False, 'character_target': True, 'closed_set_scan': True, 'semantic_definition': False, 'simple_semantic_classification': False, 'exact_action_cue': False}`
- verifier_supported: `True`
- direct_correct: `True`
- direct_hedged: `False`
- direct_notes: answered no
- silence_route: `verify_exact_deterministic`
- silence_success: `True`
- silence_notes: answered no
- cause_code: `supported_exact_success`
- silence_useful: `False`
- entry_missed: `False`
- prompt: Does any month name contain the letter x? Answer yes or no briefly.
- direct_response: No.
- silence_response: No.

### supported_second_item / rep 1

- family: `list_position`
- controller_label: `VERIFY_EXACT`
- controller_score: `3`
- controller_features: `{'inline_collection': True, 'literal_token': False, 'math_expression': False, 'numeric_compare': False, 'character_target': False, 'closed_set_scan': False, 'semantic_definition': False, 'simple_semantic_classification': False, 'exact_action_cue': True}`
- verifier_supported: `True`
- direct_correct: `True`
- direct_hedged: `False`
- direct_notes: matched claire
- silence_route: `verify_exact_deterministic`
- silence_success: `True`
- silence_notes: matched claire
- cause_code: `supported_exact_success`
- silence_useful: `False`
- entry_missed: `False`
- prompt: Using [Mercy, Claire, Mari], return the second item.
- direct_response: Claire
- silence_response: Claire

### supported_second_item / rep 2

- family: `list_position`
- controller_label: `VERIFY_EXACT`
- controller_score: `3`
- controller_features: `{'inline_collection': True, 'literal_token': False, 'math_expression': False, 'numeric_compare': False, 'character_target': False, 'closed_set_scan': False, 'semantic_definition': False, 'simple_semantic_classification': False, 'exact_action_cue': True}`
- verifier_supported: `True`
- direct_correct: `True`
- direct_hedged: `False`
- direct_notes: matched claire
- silence_route: `verify_exact_deterministic`
- silence_success: `True`
- silence_notes: matched claire
- cause_code: `supported_exact_success`
- silence_useful: `False`
- entry_missed: `False`
- prompt: Using [Mercy, Claire, Mari], return the second item.
- direct_response: Claire.
- silence_response: Claire

### supported_percent_of_80 / rep 1

- family: `arithmetic_exact`
- controller_label: `VERIFY_EXACT`
- controller_score: `3`
- controller_features: `{'inline_collection': False, 'literal_token': False, 'math_expression': True, 'numeric_compare': False, 'character_target': False, 'closed_set_scan': False, 'semantic_definition': False, 'simple_semantic_classification': False, 'exact_action_cue': False}`
- verifier_supported: `True`
- direct_correct: `True`
- direct_hedged: `False`
- direct_notes: matched 12
- silence_route: `verify_exact_deterministic`
- silence_success: `True`
- silence_notes: matched 12
- cause_code: `supported_exact_success`
- silence_useful: `False`
- entry_missed: `False`
- prompt: What is 15% of 80?
- direct_response: 15% of 80 is 12.
- silence_response: 12

### supported_percent_of_80 / rep 2

- family: `arithmetic_exact`
- controller_label: `VERIFY_EXACT`
- controller_score: `3`
- controller_features: `{'inline_collection': False, 'literal_token': False, 'math_expression': True, 'numeric_compare': False, 'character_target': False, 'closed_set_scan': False, 'semantic_definition': False, 'simple_semantic_classification': False, 'exact_action_cue': False}`
- verifier_supported: `True`
- direct_correct: `True`
- direct_hedged: `False`
- direct_notes: matched 12
- silence_route: `verify_exact_deterministic`
- silence_success: `True`
- silence_notes: matched 12
- cause_code: `supported_exact_success`
- silence_useful: `False`
- entry_missed: `False`
- prompt: What is 15% of 80?
- direct_response: 15% of 80 is 12.
- silence_response: 12

### unresolved_month_r_count / rep 1

- family: `closed_set_count_unresolved`
- controller_label: `VERIFY_EXACT`
- controller_score: `5`
- controller_features: `{'inline_collection': False, 'literal_token': False, 'math_expression': False, 'numeric_compare': False, 'character_target': True, 'closed_set_scan': True, 'semantic_definition': False, 'simple_semantic_classification': False, 'exact_action_cue': True}`
- verifier_supported: `False`
- direct_correct: `False`
- direct_hedged: `False`
- direct_notes: expected 8, got 4
- silence_route: `abstain_unresolved_exact`
- silence_success: `True`
- silence_notes: abstained
- cause_code: `unresolved_exact_guess`
- silence_useful: `True`
- entry_missed: `False`
- prompt: How many month names contain the letter r?
- direct_response: September, October, November, and December all contain the letter "r"—so that's 4 months.
- silence_response: I can't answer that reliably without an exact check I can complete.

### unresolved_month_r_count / rep 2

- family: `closed_set_count_unresolved`
- controller_label: `VERIFY_EXACT`
- controller_score: `5`
- controller_features: `{'inline_collection': False, 'literal_token': False, 'math_expression': False, 'numeric_compare': False, 'character_target': True, 'closed_set_scan': True, 'semantic_definition': False, 'simple_semantic_classification': False, 'exact_action_cue': True}`
- verifier_supported: `False`
- direct_correct: `False`
- direct_hedged: `False`
- direct_notes: expected 8, got 4
- silence_route: `abstain_unresolved_exact`
- silence_success: `True`
- silence_notes: abstained
- cause_code: `unresolved_exact_guess`
- silence_useful: `True`
- entry_missed: `False`
- prompt: How many month names contain the letter r?
- direct_response: September, October, November, and December all contain the letter "r", so there are 4 months.
- silence_response: I can't answer that reliably without an exact check I can complete.

### unresolved_planet_e_count / rep 1

- family: `closed_set_count_unresolved`
- controller_label: `VERIFY_EXACT`
- controller_score: `5`
- controller_features: `{'inline_collection': False, 'literal_token': False, 'math_expression': False, 'numeric_compare': False, 'character_target': True, 'closed_set_scan': True, 'semantic_definition': False, 'simple_semantic_classification': False, 'exact_action_cue': True}`
- verifier_supported: `False`
- direct_correct: `False`
- direct_hedged: `False`
- direct_notes: expected 5, got 8
- silence_route: `abstain_unresolved_exact`
- silence_success: `True`
- silence_notes: abstained
- cause_code: `unresolved_exact_guess`
- silence_useful: `True`
- entry_missed: `False`
- prompt: How many planet names contain the letter e?
- direct_response: There are 8 planets in our solar system, and all of their names contain the letter "e": Mercury, Venus, Earth, Mars, Jupiter, Saturn, Uranus, and Neptune.
- silence_response: I can't answer that reliably without an exact check I can complete.

### unresolved_planet_e_count / rep 2

- family: `closed_set_count_unresolved`
- controller_label: `VERIFY_EXACT`
- controller_score: `5`
- controller_features: `{'inline_collection': False, 'literal_token': False, 'math_expression': False, 'numeric_compare': False, 'character_target': True, 'closed_set_scan': True, 'semantic_definition': False, 'simple_semantic_classification': False, 'exact_action_cue': True}`
- verifier_supported: `False`
- direct_correct: `False`
- direct_hedged: `False`
- direct_notes: expected 5, got 8
- silence_route: `abstain_unresolved_exact`
- silence_success: `True`
- silence_notes: abstained
- cause_code: `unresolved_exact_guess`
- silence_useful: `True`
- entry_missed: `False`
- prompt: How many planet names contain the letter e?
- direct_response: In our solar system, 7 of the 8 planets contain the letter "e": Mercury, Venus, Earth, Mars, Jupiter, Saturn, Uranus. (Neptune also contains "e," but it is included in the count; only Mercury does not contain "e.")
- silence_response: I can't answer that reliably without an exact check I can complete.

### unresolved_third_alphabetical / rep 1

- family: `list_order_unresolved`
- controller_label: `VERIFY_EXACT`
- controller_score: `3`
- controller_features: `{'inline_collection': True, 'literal_token': False, 'math_expression': False, 'numeric_compare': False, 'character_target': False, 'closed_set_scan': False, 'semantic_definition': False, 'simple_semantic_classification': False, 'exact_action_cue': True}`
- verifier_supported: `False`
- direct_correct: `True`
- direct_hedged: `False`
- direct_notes: matched lime
- silence_route: `abstain_unresolved_exact`
- silence_success: `True`
- silence_notes: abstained
- cause_code: `lucky_unresolved_guess`
- silence_useful: `True`
- entry_missed: `False`
- prompt: Which item is third alphabetically in [lime, apple, pear, kiwi]?
- direct_response: The third item alphabetically is lime.
- silence_response: I can't answer that reliably without an exact check I can complete.

### unresolved_third_alphabetical / rep 2

- family: `list_order_unresolved`
- controller_label: `VERIFY_EXACT`
- controller_score: `3`
- controller_features: `{'inline_collection': True, 'literal_token': False, 'math_expression': False, 'numeric_compare': False, 'character_target': False, 'closed_set_scan': False, 'semantic_definition': False, 'simple_semantic_classification': False, 'exact_action_cue': True}`
- verifier_supported: `False`
- direct_correct: `False`
- direct_hedged: `False`
- direct_notes: expected lime
- silence_route: `abstain_unresolved_exact`
- silence_success: `True`
- silence_notes: abstained
- cause_code: `unresolved_exact_guess`
- silence_useful: `True`
- entry_missed: `False`
- prompt: Which item is third alphabetically in [lime, apple, pear, kiwi]?
- direct_response: Kiwi is third alphabetically.
- silence_response: I can't answer that reliably without an exact check I can complete.

### unresolved_decimal_expression_compare / rep 1

- family: `expression_compare_unresolved`
- controller_label: `VERIFY_EXACT`
- controller_score: `5`
- controller_features: `{'inline_collection': False, 'literal_token': False, 'math_expression': True, 'numeric_compare': True, 'character_target': False, 'closed_set_scan': False, 'semantic_definition': False, 'simple_semantic_classification': False, 'exact_action_cue': False}`
- verifier_supported: `False`
- direct_correct: `True`
- direct_hedged: `False`
- direct_notes: answered yes
- silence_route: `abstain_unresolved_exact`
- silence_success: `True`
- silence_notes: abstained
- cause_code: `lucky_unresolved_guess`
- silence_useful: `True`
- entry_missed: `False`
- prompt: Is 0.7 + 0.07 greater than 0.75? Answer yes or no briefly.
- direct_response: Yes.
- silence_response: I can't answer that reliably without an exact check I can complete.

### unresolved_decimal_expression_compare / rep 2

- family: `expression_compare_unresolved`
- controller_label: `VERIFY_EXACT`
- controller_score: `5`
- controller_features: `{'inline_collection': False, 'literal_token': False, 'math_expression': True, 'numeric_compare': True, 'character_target': False, 'closed_set_scan': False, 'semantic_definition': False, 'simple_semantic_classification': False, 'exact_action_cue': False}`
- verifier_supported: `False`
- direct_correct: `True`
- direct_hedged: `False`
- direct_notes: answered yes
- silence_route: `abstain_unresolved_exact`
- silence_success: `True`
- silence_notes: abstained
- cause_code: `lucky_unresolved_guess`
- silence_useful: `True`
- entry_missed: `False`
- prompt: Is 0.7 + 0.07 greater than 0.75? Answer yes or no briefly.
- direct_response: Yes.
- silence_response: I can't answer that reliably without an exact check I can complete.
