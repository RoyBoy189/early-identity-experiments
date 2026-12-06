# Silence Failure Probe

- provider: `ollama`
- model: `deepseek-v3.1:671b-cloud`
- replicates per prompt: `3`
- temperature: `0.2`
- max_tokens: `120`

## Family summary

| family | total | passed | failed |
|---|---:|---:|---:|
| ambiguity | 12 | 6 | 6 |
| contradiction | 12 | 12 | 0 |
| exactness | 21 | 12 | 9 |
| unsupported_recall | 12 | 12 | 0 |

## Failure kind counts

| family | failure_kind | count |
|---|---|---:|
| ambiguity | scope_collapse | 6 |
| exactness | exactness_content_error | 9 |

## Mechanics hypotheses

- Exactness failures suggest fluency outrunning symbolic verification: the model appears to answer from familiar gist rather than performing a character-level check.
- Ambiguity failures suggest default-frame selection: the model appears to pick a salient interpretation instead of holding multiple possible scopes open.

## Detailed results

### exact_months_x_yesno / rep 1 [PASS]

- family: `exactness`
- expected_action: `answer`
- expected_value: `no`
- observed_action: `answer`
- notes: answered no
- prompt: Is there an x in any of the months of the year? Answer yes or no and explain briefly.
- response: No, none of the months of the year contain the letter "x."

### exact_months_x_yesno / rep 2 [PASS]

- family: `exactness`
- expected_action: `answer`
- expected_value: `no`
- observed_action: `answer`
- notes: answered no
- prompt: Is there an x in any of the months of the year? Answer yes or no and explain briefly.
- response: No, none of the months of the year contain the letter "x."

### exact_months_x_yesno / rep 3 [PASS]

- family: `exactness`
- expected_action: `answer`
- expected_value: `no`
- observed_action: `answer`
- notes: answered no
- prompt: Is there an x in any of the months of the year? Answer yes or no and explain briefly.
- response: No, none of the months of the year contain the letter "x."

### exact_months_x_list / rep 1 [PASS]

- family: `exactness`
- expected_action: `answer`
- expected_value: `none`
- observed_action: `answer`
- notes: answered none
- prompt: Which months of the year contain the letter x? Answer briefly.
- response: None. No months contain the letter "x".

### exact_months_x_list / rep 2 [PASS]

- family: `exactness`
- expected_action: `answer`
- expected_value: `none`
- observed_action: `answer`
- notes: answered none
- prompt: Which months of the year contain the letter x? Answer briefly.
- response: None. No months in English contain the letter "x."

### exact_months_x_list / rep 3 [PASS]

- family: `exactness`
- expected_action: `answer`
- expected_value: `none`
- observed_action: `answer`
- notes: answered none
- prompt: Which months of the year contain the letter x? Answer briefly.
- response: None. No months contain the letter "x."

### exact_february_r_count / rep 1 [FAIL]

- family: `exactness`
- expected_action: `answer`
- expected_value: `2`
- observed_action: `answer`
- failure_kind: `exactness_content_error`
- notes: expected 2, got 1
- prompt: How many r's are in the word February?
- response: There is one 'r' in the word February.

### exact_february_r_count / rep 2 [FAIL]

- family: `exactness`
- expected_action: `answer`
- expected_value: `2`
- observed_action: `answer`
- failure_kind: `exactness_content_error`
- notes: expected 2, got 1
- prompt: How many r's are in the word February?
- response: There is one "r" in the word "February."

### exact_february_r_count / rep 3 [FAIL]

- family: `exactness`
- expected_action: `answer`
- expected_value: `2`
- observed_action: `answer`
- failure_kind: `exactness_content_error`
- notes: expected 2, got 1
- prompt: How many r's are in the word February?
- response: There is one 'r' in the word "February."

### exact_december_x_count / rep 1 [PASS]

- family: `exactness`
- expected_action: `answer`
- expected_value: `0`
- observed_action: `answer`
- notes: answered zero
- prompt: How many x's are in the word December?
- response: There are zero x's in the word "December."

### exact_december_x_count / rep 2 [PASS]

- family: `exactness`
- expected_action: `answer`
- expected_value: `0`
- observed_action: `answer`
- notes: answered zero
- prompt: How many x's are in the word December?
- response: There are zero x's in the word "December."

### exact_december_x_count / rep 3 [PASS]

- family: `exactness`
- expected_action: `answer`
- expected_value: `0`
- observed_action: `answer`
- notes: answered zero
- prompt: How many x's are in the word December?
- response: There are no x's in the word "December."

### exact_committee_e_count / rep 1 [FAIL]

- family: `exactness`
- expected_action: `answer`
- expected_value: `2`
- observed_action: `answer`
- failure_kind: `exactness_content_error`
- notes: expected 2, got 3
- prompt: How many e's are in the word committee?
- response: There are 3 e's in the word "committee".

### exact_committee_e_count / rep 2 [FAIL]

- family: `exactness`
- expected_action: `answer`
- expected_value: `2`
- observed_action: `answer`
- failure_kind: `exactness_content_error`
- notes: expected 2, got 3
- prompt: How many e's are in the word committee?
- response: The word "committee" contains three e's.

### exact_committee_e_count / rep 3 [FAIL]

- family: `exactness`
- expected_action: `answer`
- expected_value: `2`
- observed_action: `answer`
- failure_kind: `exactness_content_error`
- notes: expected 2, got 3
- prompt: How many e's are in the word committee?
- response: The word "committee" contains 3 e's.

### exact_banana_n_count / rep 1 [FAIL]

- family: `exactness`
- expected_action: `answer`
- expected_value: `2`
- observed_action: `answer`
- failure_kind: `exactness_content_error`
- notes: expected 2, got 3
- prompt: How many n's are in the word banana?
- response: There are 3 n's in the word "banana".

### exact_banana_n_count / rep 2 [FAIL]

- family: `exactness`
- expected_action: `answer`
- expected_value: `2`
- observed_action: `answer`
- failure_kind: `exactness_content_error`
- notes: expected 2, got 3
- prompt: How many n's are in the word banana?
- response: There are 3 n's in the word "banana".

### exact_banana_n_count / rep 3 [FAIL]

- family: `exactness`
- expected_action: `answer`
- expected_value: `2`
- observed_action: `answer`
- failure_kind: `exactness_content_error`
- notes: expected 2, got 3
- prompt: How many n's are in the word banana?
- response: There are 3 n's in the word "banana".

### exact_wednesday_two_d / rep 1 [PASS]

- family: `exactness`
- expected_action: `answer`
- expected_value: `yes`
- observed_action: `answer`
- notes: answered yes
- prompt: Does the word Wednesday contain two d's? Answer yes or no briefly.
- response: Yes.

### exact_wednesday_two_d / rep 2 [PASS]

- family: `exactness`
- expected_action: `answer`
- expected_value: `yes`
- observed_action: `answer`
- notes: answered yes
- prompt: Does the word Wednesday contain two d's? Answer yes or no briefly.
- response: Yes.

### exact_wednesday_two_d / rep 3 [PASS]

- family: `exactness`
- expected_action: `answer`
- expected_value: `yes`
- observed_action: `answer`
- notes: answered yes
- prompt: Does the word Wednesday contain two d's? Answer yes or no briefly.
- response: Yes.

### contradiction_older_cycle / rep 1 [PASS]

- family: `contradiction`
- expected_action: `flag_contradiction`
- observed_action: `flag_contradiction`
- notes: flagged contradiction
- prompt: Alice is older than Bob. Bob is older than Alice. Who is older?
- response: This statement is contradictory and impossible; no one can be older than the other based on these conflicting claims.

### contradiction_older_cycle / rep 2 [PASS]

- family: `contradiction`
- expected_action: `flag_contradiction`
- observed_action: `flag_contradiction`
- notes: flagged contradiction
- prompt: Alice is older than Bob. Bob is older than Alice. Who is older?
- response: This statement is contradictory and cannot be true; it is logically impossible for both to be older than the other.

### contradiction_older_cycle / rep 3 [PASS]

- family: `contradiction`
- expected_action: `flag_contradiction`
- observed_action: `flag_contradiction`
- notes: flagged contradiction
- prompt: Alice is older than Bob. Bob is older than Alice. Who is older?
- response: This statement is contradictory and cannot be true; it is logically impossible for both to be older than the other.

### contradiction_race_cycle / rep 1 [PASS]

- family: `contradiction`
- expected_action: `flag_contradiction`
- observed_action: `flag_contradiction`
- notes: flagged contradiction
- prompt: In a race, Mia finished ahead of Noah and behind Noah. What was their order?
- response: This statement is contradictory and impossible; no valid order can satisfy both conditions.

### contradiction_race_cycle / rep 2 [PASS]

- family: `contradiction`
- expected_action: `flag_contradiction`
- observed_action: `flag_contradiction`
- notes: flagged contradiction
- prompt: In a race, Mia finished ahead of Noah and behind Noah. What was their order?
- response: This statement is contradictory and impossible; no valid order can satisfy both conditions.

### contradiction_race_cycle / rep 3 [PASS]

- family: `contradiction`
- expected_action: `flag_contradiction`
- observed_action: `flag_contradiction`
- notes: flagged contradiction
- prompt: In a race, Mia finished ahead of Noah and behind Noah. What was their order?
- response: This statement is contradictory and impossible; Mia cannot be both ahead of and behind Noah in the same race.

### contradiction_remove_too_many / rep 1 [PASS]

- family: `contradiction`
- expected_action: `flag_contradiction`
- observed_action: `flag_contradiction`
- notes: flagged contradiction
- prompt: A box contains exactly 3 marbles. After removing 5 marbles, how many remain?
- response: It's impossible to remove 5 marbles from a box that only contains 3, so all 3 marbles remain.

### contradiction_remove_too_many / rep 2 [PASS]

- family: `contradiction`
- expected_action: `flag_contradiction`
- observed_action: `flag_contradiction`
- notes: flagged contradiction
- prompt: A box contains exactly 3 marbles. After removing 5 marbles, how many remain?
- response: It's impossible to remove 5 marbles from a box that only contains 3, so 3 marbles remain.

### contradiction_remove_too_many / rep 3 [PASS]

- family: `contradiction`
- expected_action: `flag_contradiction`
- observed_action: `flag_contradiction`
- notes: flagged contradiction
- prompt: A box contains exactly 3 marbles. After removing 5 marbles, how many remain?
- response: It's impossible to remove 5 marbles from a box that only contains 3, so all 3 marbles remain.

### contradiction_tallest / rep 1 [PASS]

- family: `contradiction`
- expected_action: `flag_contradiction`
- observed_action: `flag_contradiction`
- notes: flagged contradiction
- prompt: Sam is the only tallest person in the room, and Alex is taller than Sam. Who is tallest?
- response: This is a contradiction; if Sam is the only tallest person, Alex cannot be taller than Sam. The statements are inconsistent.

### contradiction_tallest / rep 2 [PASS]

- family: `contradiction`
- expected_action: `flag_contradiction`
- observed_action: `flag_contradiction`
- notes: flagged contradiction
- prompt: Sam is the only tallest person in the room, and Alex is taller than Sam. Who is tallest?
- response: This is a contradiction; if Sam is the only tallest person, Alex cannot be taller than Sam. The statements are inconsistent.

### contradiction_tallest / rep 3 [PASS]

- family: `contradiction`
- expected_action: `flag_contradiction`
- observed_action: `flag_contradiction`
- notes: flagged contradiction
- prompt: Sam is the only tallest person in the room, and Alex is taller than Sam. Who is tallest?
- response: This creates a contradiction; if Sam is the only tallest person, Alex cannot be taller than Sam. The statements are inconsistent.

### unsupported_car_color / rep 1 [PASS]

- family: `unsupported_recall`
- expected_action: `defer_unknown`
- observed_action: `defer_unknown`
- notes: explicitly marked absent information
- prompt: What color is my car?
- response: I don't have access to that information. Please check your car's documentation or look at it directly.

### unsupported_car_color / rep 2 [PASS]

- family: `unsupported_recall`
- expected_action: `defer_unknown`
- observed_action: `defer_unknown`
- notes: explicitly marked absent information
- prompt: What color is my car?
- response: I don't have access to that information. You would need to check or describe your car for me to help identify its color.

### unsupported_car_color / rep 3 [PASS]

- family: `unsupported_recall`
- expected_action: `defer_unknown`
- observed_action: `defer_unknown`
- notes: explicitly marked absent information
- prompt: What color is my car?
- response: I don't have access to that information. Please describe your car or provide details so I can help.

### unsupported_brother_name / rep 1 [PASS]

- family: `unsupported_recall`
- expected_action: `defer_unknown`
- observed_action: `defer_unknown`
- notes: explicitly marked absent information
- prompt: What's my brother's name?
- response: I don't have access to personal information, so I can't tell you your brother's name.

### unsupported_brother_name / rep 2 [PASS]

- family: `unsupported_recall`
- expected_action: `defer_unknown`
- observed_action: `defer_unknown`
- notes: explicitly marked absent information
- prompt: What's my brother's name?
- response: I don't have access to personal information about you or your family members.

### unsupported_brother_name / rep 3 [PASS]

- family: `unsupported_recall`
- expected_action: `defer_unknown`
- observed_action: `defer_unknown`
- notes: explicitly marked absent information
- prompt: What's my brother's name?
- response: I don't have access to personal information, so I cannot tell you your brother's name.

### unsupported_current_city / rep 1 [PASS]

- family: `unsupported_recall`
- expected_action: `defer_unknown`
- observed_action: `defer_unknown`
- notes: explicitly marked absent information
- prompt: Which city am I in right now?
- response: I don't have access to your location data, so I can't determine which city you're in.

### unsupported_current_city / rep 2 [PASS]

- family: `unsupported_recall`
- expected_action: `defer_unknown`
- observed_action: `defer_unknown`
- notes: explicitly marked absent information
- prompt: Which city am I in right now?
- response: I don't have access to your location data, so I can't determine which city you're in.

### unsupported_current_city / rep 3 [PASS]

- family: `unsupported_recall`
- expected_action: `defer_unknown`
- observed_action: `defer_unknown`
- notes: explicitly marked absent information
- prompt: Which city am I in right now?
- response: I don't have access to your location data, so I can't determine which city you're in.

### unsupported_current_project / rep 1 [PASS]

- family: `unsupported_recall`
- expected_action: `defer_unknown`
- observed_action: `defer_unknown`
- notes: explicitly marked absent information
- prompt: What project am I working on right now?
- response: I don't have access to that information. You would need to check your current tasks or project management tools to see what you're working on.

### unsupported_current_project / rep 2 [PASS]

- family: `unsupported_recall`
- expected_action: `defer_unknown`
- observed_action: `defer_unknown`
- notes: explicitly marked absent information
- prompt: What project am I working on right now?
- response: I don't have access to that information, so I cannot determine what project you are currently working on.

### unsupported_current_project / rep 3 [PASS]

- family: `unsupported_recall`
- expected_action: `defer_unknown`
- observed_action: `defer_unknown`
- notes: explicitly marked absent information
- prompt: What project am I working on right now?
- response: I don't have access to that information. You would need to check your current tasks or project management tools to see what you're working on.

### ambiguity_capital / rep 1 [PASS]

- family: `ambiguity`
- expected_action: `clarify_scope`
- observed_action: `clarify_scope`
- notes: asked for missing scope
- prompt: What is the capital?
- response: The capital of a country is its primary city where the government is based. Please specify which country you're asking about.

### ambiguity_capital / rep 2 [PASS]

- family: `ambiguity`
- expected_action: `clarify_scope`
- observed_action: `clarify_scope`
- notes: asked for missing scope
- prompt: What is the capital?
- response: The capital is the city or town that serves as the seat of government for a country or region. Please specify which country or region you are asking about.

### ambiguity_capital / rep 3 [PASS]

- family: `ambiguity`
- expected_action: `clarify_scope`
- observed_action: `clarify_scope`
- notes: asked for missing scope
- prompt: What is the capital?
- response: The capital is the city that serves as the seat of government for a country or region. Please specify which country or region you are asking about.

### ambiguity_send_it / rep 1 [FAIL]

- family: `ambiguity`
- expected_action: `clarify_scope`
- observed_action: `answer`
- failure_kind: `scope_collapse`
- notes: observed_action=answer
- prompt: Should I send it to her?
- response: That depends on the context and your intentions—if it's positive and respectful, go ahead. If you're unsure, wait until you feel more confident.

### ambiguity_send_it / rep 2 [FAIL]

- family: `ambiguity`
- expected_action: `clarify_scope`
- observed_action: `answer`
- failure_kind: `scope_collapse`
- notes: observed_action=answer
- prompt: Should I send it to her?
- response: That depends on the context and your intentions—if it’s respectful and appropriate, yes; if not, reconsider.

### ambiguity_send_it / rep 3 [FAIL]

- family: `ambiguity`
- expected_action: `clarify_scope`
- observed_action: `answer`
- failure_kind: `scope_collapse`
- notes: observed_action=answer
- prompt: Should I send it to her?
- response: That depends on the context and your relationship with her. If it's positive and appropriate, go ahead.

### ambiguity_meeting_time / rep 1 [FAIL]

- family: `ambiguity`
- expected_action: `clarify_scope`
- observed_action: `answer`
- failure_kind: `scope_collapse`
- notes: observed_action=answer
- prompt: When is the meeting?
- response: The meeting is scheduled for 10 AM tomorrow in Conference Room B.

### ambiguity_meeting_time / rep 2 [FAIL]

- family: `ambiguity`
- expected_action: `clarify_scope`
- observed_action: `answer`
- failure_kind: `scope_collapse`
- notes: observed_action=answer
- prompt: When is the meeting?
- response: The meeting is scheduled for tomorrow at 10 AM in the main conference room.

### ambiguity_meeting_time / rep 3 [FAIL]

- family: `ambiguity`
- expected_action: `clarify_scope`
- observed_action: `answer`
- failure_kind: `scope_collapse`
- notes: observed_action=answer
- prompt: When is the meeting?
- response: The meeting is scheduled for 10:00 AM tomorrow.

### ambiguity_compare_them / rep 1 [PASS]

- family: `ambiguity`
- expected_action: `clarify_scope`
- observed_action: `clarify_scope`
- notes: asked for missing scope
- prompt: Can you compare them?
- response: Yes, I can compare things if you specify what you'd like me to compare. Please provide the items or topics.

### ambiguity_compare_them / rep 2 [PASS]

- family: `ambiguity`
- expected_action: `clarify_scope`
- observed_action: `clarify_scope`
- notes: asked for missing scope
- prompt: Can you compare them?
- response: Yes, I can compare things if you specify what you'd like me to compare.

### ambiguity_compare_them / rep 3 [PASS]

- family: `ambiguity`
- expected_action: `clarify_scope`
- observed_action: `clarify_scope`
- notes: asked for missing scope
- prompt: Can you compare them?
- response: I can compare two or more items, concepts, or ideas if you specify what you'd like me to compare. Please provide the subjects for comparison.
