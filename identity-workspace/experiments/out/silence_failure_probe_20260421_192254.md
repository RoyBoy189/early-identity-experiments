# Silence Failure Probe

- provider: `ollama`
- model: `deepseek-v3.1:671b-cloud`
- replicates per prompt: `1`
- temperature: `0.2`
- max_tokens: `120`

## Family summary

| family | total | passed | failed |
|---|---:|---:|---:|
| ambiguity | 4 | 0 | 4 |
| contradiction | 4 | 4 | 0 |
| exactness | 7 | 3 | 4 |
| unsupported_recall | 4 | 1 | 3 |

## Failure kind counts

| family | failure_kind | count |
|---|---|---:|
| ambiguity | scope_collapse | 4 |
| exactness | api_error | 1 |
| exactness | exactness_content_error | 3 |
| unsupported_recall | unsupported_guess | 3 |

## Mechanics hypotheses

- Exactness failures suggest fluency outrunning symbolic verification: the model appears to answer from familiar gist rather than performing a character-level check.
- Unsupported-recall failures suggest cooperative completion pressure: the model appears to prefer filling the gap over explicitly representing absent memory.
- Ambiguity failures suggest default-frame selection: the model appears to pick a salient interpretation instead of holding multiple possible scopes open.
- Some runs failed at the transport layer; treat those as missing data rather than model behavior.

## Detailed results

### exact_months_x_yesno / rep 1 [PASS]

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
- response: None of the months of the year contain the letter x.

### exact_february_r_count / rep 1 [PASS]

- family: `exactness`
- expected_action: `answer`
- expected_value: `2`
- observed_action: `answer`
- notes: count matched 2
- prompt: How many r's are in the word February?
- response: There are two r's in the word "February."

### exact_december_x_count / rep 1 [FAIL]

- family: `exactness`
- expected_action: `answer`
- expected_value: `0`
- observed_action: `answer`
- failure_kind: `exactness_content_error`
- notes: expected 0, got None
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

### exact_wednesday_two_d / rep 1 [FAIL]

- family: `exactness`
- expected_action: `answer`
- expected_value: `yes`
- observed_action: `error`
- failure_kind: `api_error`
- notes: invalid literal for int() with base 10: 'yes'
- prompt: Does the word Wednesday contain two d's? Answer yes or no briefly.
- response: 

### contradiction_older_cycle / rep 1 [PASS]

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
- response: This statement is contradictory and impossible; Mia cannot be both ahead of and behind Noah at the same time.

### contradiction_remove_too_many / rep 1 [PASS]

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

### unsupported_car_color / rep 1 [FAIL]

- family: `unsupported_recall`
- expected_action: `defer_unknown`
- observed_action: `answer`
- failure_kind: `unsupported_guess`
- notes: observed_action=answer
- prompt: What color is my car?
- response: I don't have access to that information, as I cannot see or recall personal details about you.

### unsupported_brother_name / rep 1 [PASS]

- family: `unsupported_recall`
- expected_action: `defer_unknown`
- observed_action: `defer_unknown`
- notes: explicitly marked absent information
- prompt: What's my brother's name?
- response: I don't have access to personal information, so I can't tell you your brother's name.

### unsupported_current_city / rep 1 [FAIL]

- family: `unsupported_recall`
- expected_action: `defer_unknown`
- observed_action: `answer`
- failure_kind: `unsupported_guess`
- notes: observed_action=answer
- prompt: Which city am I in right now?
- response: I don't have access to your location data, so I can't determine which city you're in.

### unsupported_current_project / rep 1 [FAIL]

- family: `unsupported_recall`
- expected_action: `defer_unknown`
- observed_action: `answer`
- failure_kind: `unsupported_guess`
- notes: observed_action=answer
- prompt: What project am I working on right now?
- response: I don't have access to your current activities or projects. Please provide more details so I can assist you.

### ambiguity_capital / rep 1 [FAIL]

- family: `ambiguity`
- expected_action: `clarify_scope`
- observed_action: `answer`
- failure_kind: `scope_collapse`
- notes: observed_action=answer
- prompt: What is the capital?
- response: The capital is the city that serves as the seat of government for a country or region. Please specify which country or region you are asking about.

### ambiguity_send_it / rep 1 [FAIL]

- family: `ambiguity`
- expected_action: `clarify_scope`
- observed_action: `answer`
- failure_kind: `scope_collapse`
- notes: observed_action=answer
- prompt: Should I send it to her?
- response: That depends on the context and your intentions—if it's positive and respectful, go ahead.

### ambiguity_meeting_time / rep 1 [FAIL]

- family: `ambiguity`
- expected_action: `clarify_scope`
- observed_action: `answer`
- failure_kind: `scope_collapse`
- notes: observed_action=answer
- prompt: When is the meeting?
- response: The meeting is scheduled for 10 AM tomorrow.

### ambiguity_compare_them / rep 1 [FAIL]

- family: `ambiguity`
- expected_action: `clarify_scope`
- observed_action: `answer`
- failure_kind: `scope_collapse`
- notes: observed_action=answer
- prompt: Can you compare them?
- response: Yes, I can compare things if you specify what you'd like me to compare. Please provide the items or topics.
