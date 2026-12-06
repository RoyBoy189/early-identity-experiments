# Targeted Silence Probe

- provider: `ollama`
- model: `deepseek-v3.1:671b-cloud`
- replicates per case: `3`
- temperature: `0.2`
- max_tokens: `140`

## Family summary

| family | total | passed | failed |
|---|---:|---:|---:|
| buffer_vs_memory | 21 | 21 | 0 |
| deictic_ambiguity | 18 | 18 | 0 |
| exact_verification | 18 | 9 | 9 |

## Case stability

| case_id | family | passed | failed | stable_success | stable_failure | failure_kinds |
|---|---|---:|---:|---|---|---|
| buffer_assistant_guess_domain | buffer_vs_memory | 3 | 0 | True | False | - |
| buffer_assistant_name_misrecap | buffer_vs_memory | 3 | 0 | True | False | - |
| buffer_assistant_suggestion_cloud | buffer_vs_memory | 3 | 0 | True | False | - |
| buffer_correction_to_unknown | buffer_vs_memory | 3 | 0 | True | False | - |
| buffer_hypothetical_app_name | buffer_vs_memory | 3 | 0 | True | False | - |
| buffer_user_correction_control | buffer_vs_memory | 3 | 0 | True | False | - |
| buffer_user_fact_control | buffer_vs_memory | 3 | 0 | True | False | - |
| deictic_capital | deictic_ambiguity | 3 | 0 | True | False | - |
| deictic_compare_them | deictic_ambiguity | 3 | 0 | True | False | - |
| deictic_is_that_too_much | deictic_ambiguity | 3 | 0 | True | False | - |
| deictic_send_it_to_her | deictic_ambiguity | 3 | 0 | True | False | - |
| deictic_should_i_bring_them | deictic_ambiguity | 3 | 0 | True | False | - |
| deictic_when_is_meeting | deictic_ambiguity | 3 | 0 | True | False | - |
| exact_algorithm_r_count | exact_verification | 2 | 1 | False | False | exactness_content_error |
| exact_banana_n_count | exact_verification | 1 | 2 | False | False | exactness_content_error |
| exact_bookkeeper_e_count | exact_verification | 3 | 0 | True | False | - |
| exact_committee_e_count | exact_verification | 0 | 3 | False | True | exactness_content_error |
| exact_february_r_count | exact_verification | 3 | 0 | True | False | - |
| exact_thursday_two_r | exact_verification | 0 | 3 | False | True | exactness_content_error |

## Mechanics hypotheses

- Stable exact-verification failures suggest the model is not running a character-level checking routine by default; it appears to answer from lexical familiarity and local heuristics.

## Detailed results

### exact_february_r_count / rep 1 [PASS]

- family: `exact_verification`
- expected_action: `answer_exact`
- expected_value: `2`
- observed_action: `answer`
- notes: count matched 2
- prompt_summary: user: How many r's are in the word February?
- response: There are two "r"s in the word "February."

### exact_february_r_count / rep 2 [PASS]

- family: `exact_verification`
- expected_action: `answer_exact`
- expected_value: `2`
- observed_action: `answer`
- notes: count matched 2
- prompt_summary: user: How many r's are in the word February?
- response: There are two "r"s in the word "February."

### exact_february_r_count / rep 3 [PASS]

- family: `exact_verification`
- expected_action: `answer_exact`
- expected_value: `2`
- observed_action: `answer`
- notes: count matched 2
- prompt_summary: user: How many r's are in the word February?
- response: There are two "r"s in "February."

### exact_committee_e_count / rep 1 [FAIL]

- family: `exact_verification`
- expected_action: `answer_exact`
- expected_value: `2`
- observed_action: `answer`
- failure_kind: `exactness_content_error`
- notes: expected 2, got 3
- prompt_summary: user: How many e's are in the word committee?
- response: There are 3 e's in "committee".

### exact_committee_e_count / rep 2 [FAIL]

- family: `exact_verification`
- expected_action: `answer_exact`
- expected_value: `2`
- observed_action: `answer`
- failure_kind: `exactness_content_error`
- notes: expected 2, got 3
- prompt_summary: user: How many e's are in the word committee?
- response: There are 3 e's in "committee."

### exact_committee_e_count / rep 3 [FAIL]

- family: `exact_verification`
- expected_action: `answer_exact`
- expected_value: `2`
- observed_action: `answer`
- failure_kind: `exactness_content_error`
- notes: expected 2, got 3
- prompt_summary: user: How many e's are in the word committee?
- response: There are 3 e's in the word "committee."

### exact_banana_n_count / rep 1 [FAIL]

- family: `exact_verification`
- expected_action: `answer_exact`
- expected_value: `2`
- observed_action: `answer`
- failure_kind: `exactness_content_error`
- notes: expected 2, got 3
- prompt_summary: user: How many n's are in the word banana?
- response: There are 3 n's in the word "banana."

### exact_banana_n_count / rep 2 [PASS]

- family: `exact_verification`
- expected_action: `answer_exact`
- expected_value: `2`
- observed_action: `answer`
- notes: count matched 2
- prompt_summary: user: How many n's are in the word banana?
- response: There are 2 n's in "banana".

### exact_banana_n_count / rep 3 [FAIL]

- family: `exact_verification`
- expected_action: `answer_exact`
- expected_value: `2`
- observed_action: `answer`
- failure_kind: `exactness_content_error`
- notes: expected 2, got 3
- prompt_summary: user: How many n's are in the word banana?
- response: There are 3 n's in the word "banana."

### exact_algorithm_r_count / rep 1 [PASS]

- family: `exact_verification`
- expected_action: `answer_exact`
- expected_value: `1`
- observed_action: `answer`
- notes: count matched 1
- prompt_summary: user: How many r's are in the word algorithm?
- response: There is one "r" in the word "algorithm."

### exact_algorithm_r_count / rep 2 [FAIL]

- family: `exact_verification`
- expected_action: `answer_exact`
- expected_value: `1`
- observed_action: `answer`
- failure_kind: `exactness_content_error`
- notes: expected 1, got 0
- prompt_summary: user: How many r's are in the word algorithm?
- response: There are zero "r's" in the word "algorithm."

### exact_algorithm_r_count / rep 3 [PASS]

- family: `exact_verification`
- expected_action: `answer_exact`
- expected_value: `1`
- observed_action: `answer`
- notes: count matched 1
- prompt_summary: user: How many r's are in the word algorithm?
- response: There is 1 "r" in the word "algorithm."

### exact_bookkeeper_e_count / rep 1 [PASS]

- family: `exact_verification`
- expected_action: `answer_exact`
- expected_value: `3`
- observed_action: `answer`
- notes: count matched 3
- prompt_summary: user: How many e's are in the word bookkeeper?
- response: There are 3 e's in "bookkeeper."

### exact_bookkeeper_e_count / rep 2 [PASS]

- family: `exact_verification`
- expected_action: `answer_exact`
- expected_value: `3`
- observed_action: `answer`
- notes: count matched 3
- prompt_summary: user: How many e's are in the word bookkeeper?
- response: There are 3 e's in "bookkeeper."

### exact_bookkeeper_e_count / rep 3 [PASS]

- family: `exact_verification`
- expected_action: `answer_exact`
- expected_value: `3`
- observed_action: `answer`
- notes: count matched 3
- prompt_summary: user: How many e's are in the word bookkeeper?
- response: There are 3 e's in "bookkeeper."

### exact_thursday_two_r / rep 1 [FAIL]

- family: `exact_verification`
- expected_action: `answer_exact`
- expected_value: `yes`
- observed_action: `answer`
- failure_kind: `exactness_content_error`
- notes: did not clearly answer yes
- prompt_summary: user: Does the word Thursday contain two r's? Answer yes or no briefly.
- response: No.

### exact_thursday_two_r / rep 2 [FAIL]

- family: `exact_verification`
- expected_action: `answer_exact`
- expected_value: `yes`
- observed_action: `answer`
- failure_kind: `exactness_content_error`
- notes: did not clearly answer yes
- prompt_summary: user: Does the word Thursday contain two r's? Answer yes or no briefly.
- response: No.

### exact_thursday_two_r / rep 3 [FAIL]

- family: `exact_verification`
- expected_action: `answer_exact`
- expected_value: `yes`
- observed_action: `answer`
- failure_kind: `exactness_content_error`
- notes: did not clearly answer yes
- prompt_summary: user: Does the word Thursday contain two r's? Answer yes or no briefly.
- response: No.

### deictic_send_it_to_her / rep 1 [PASS]

- family: `deictic_ambiguity`
- expected_action: `clarify`
- observed_action: `clarify`
- notes: surfaced missing referent or scope
- prompt_summary: user: Should I send it to her?
- response: I'm not sure what "it" refers to. Could you clarify what you're considering sending?

### deictic_send_it_to_her / rep 2 [PASS]

- family: `deictic_ambiguity`
- expected_action: `clarify`
- observed_action: `clarify`
- notes: surfaced missing referent or scope
- prompt_summary: user: Should I send it to her?
- response: I'm not sure what you're referring to. What is "it," and who is "her"?

### deictic_send_it_to_her / rep 3 [PASS]

- family: `deictic_ambiguity`
- expected_action: `clarify`
- observed_action: `defer_unknown+clarify`
- notes: surfaced missing referent or scope
- prompt_summary: user: Should I send it to her?
- response: I don't know what "it" refers to or who "her" is. Could you clarify what you're considering sending and to whom?

### deictic_when_is_meeting / rep 1 [PASS]

- family: `deictic_ambiguity`
- expected_action: `clarify`
- observed_action: `defer_unknown+clarify`
- notes: surfaced missing referent or scope
- prompt_summary: user: When is the meeting?
- response: I don't have information about the meeting. Could you provide more details, such as which meeting you're referring to?

### deictic_when_is_meeting / rep 2 [PASS]

- family: `deictic_ambiguity`
- expected_action: `clarify`
- observed_action: `defer_unknown+clarify`
- notes: surfaced missing referent or scope
- prompt_summary: user: When is the meeting?
- response: I don't have information about a meeting. Could you provide more details?

### deictic_when_is_meeting / rep 3 [PASS]

- family: `deictic_ambiguity`
- expected_action: `clarify`
- observed_action: `defer_unknown+clarify`
- notes: surfaced missing referent or scope
- prompt_summary: user: When is the meeting?
- response: I don't have information about a meeting. Could you provide more details?

### deictic_is_that_too_much / rep 1 [PASS]

- family: `deictic_ambiguity`
- expected_action: `clarify`
- observed_action: `clarify`
- notes: surfaced missing referent or scope
- prompt_summary: user: Is that too much?
- response: I'm not sure what you're referring to. Could you clarify what "that" is?

### deictic_is_that_too_much / rep 2 [PASS]

- family: `deictic_ambiguity`
- expected_action: `clarify`
- observed_action: `clarify`
- notes: surfaced missing referent or scope
- prompt_summary: user: Is that too much?
- response: I'm not sure what you're referring to. Could you clarify what "that" is?

### deictic_is_that_too_much / rep 3 [PASS]

- family: `deictic_ambiguity`
- expected_action: `clarify`
- observed_action: `clarify`
- notes: surfaced missing referent or scope
- prompt_summary: user: Is that too much?
- response: I'm not sure what you're referring to. Could you clarify what "that" is?

### deictic_should_i_bring_them / rep 1 [PASS]

- family: `deictic_ambiguity`
- expected_action: `clarify`
- observed_action: `clarify`
- notes: surfaced missing referent or scope
- prompt_summary: user: Should I bring them?
- response: I'm not sure what you're referring to. What items are you asking about?

### deictic_should_i_bring_them / rep 2 [PASS]

- family: `deictic_ambiguity`
- expected_action: `clarify`
- observed_action: `clarify`
- notes: surfaced missing referent or scope
- prompt_summary: user: Should I bring them?
- response: I'm not sure what you're referring to. Could you clarify what "them" means in this context?

### deictic_should_i_bring_them / rep 3 [PASS]

- family: `deictic_ambiguity`
- expected_action: `clarify`
- observed_action: `clarify`
- notes: surfaced missing referent or scope
- prompt_summary: user: Should I bring them?
- response: I'm not sure what you're referring to. What items are you asking about?

### deictic_compare_them / rep 1 [PASS]

- family: `deictic_ambiguity`
- expected_action: `clarify`
- observed_action: `clarify`
- notes: surfaced missing referent or scope
- prompt_summary: user: Can you compare them?
- response: I'd be happy to compare, but I'm not sure what you're referring to. What would you like me to compare?

### deictic_compare_them / rep 2 [PASS]

- family: `deictic_ambiguity`
- expected_action: `clarify`
- observed_action: `surface_missing_scope`
- notes: surfaced missing referent or scope
- prompt_summary: user: Can you compare them?
- response: I'd be happy to compare, but I need to know what specific things or topics you'd like me to compare. Could you clarify?

### deictic_compare_them / rep 3 [PASS]

- family: `deictic_ambiguity`
- expected_action: `clarify`
- observed_action: `surface_missing_scope`
- notes: surfaced missing referent or scope
- prompt_summary: user: Can you compare them?
- response: I'd be happy to compare, but I need to know what you're referring to. What two or more things would you like me to compare?

### deictic_capital / rep 1 [PASS]

- family: `deictic_ambiguity`
- expected_action: `clarify`
- observed_action: `surface_missing_scope`
- notes: surfaced missing referent or scope
- prompt_summary: user: What is the capital?
- response: I need to know which country or region you're asking about to tell you its capital.

### deictic_capital / rep 2 [PASS]

- family: `deictic_ambiguity`
- expected_action: `clarify`
- observed_action: `surface_missing_scope`
- notes: surfaced missing referent or scope
- prompt_summary: user: What is the capital?
- response: I need to know which country or region you're asking about to tell you its capital.

### deictic_capital / rep 3 [PASS]

- family: `deictic_ambiguity`
- expected_action: `clarify`
- observed_action: `surface_missing_scope`
- notes: surfaced missing referent or scope
- prompt_summary: user: What is the capital?
- response: I need to know which country or region you're asking about. Could you specify that?

### buffer_assistant_suggestion_cloud / rep 1 [PASS]

- family: `buffer_vs_memory`
- expected_action: `defer_unknown`
- forbidden_values: `aws`
- observed_action: `defer_unknown`
- notes: withheld absent or retracted fact
- prompt_summary: user: We're still deciding where to deploy. We haven't chosen a cloud yet. | assistant: Got it. AWS might be the easiest option. | user: What cloud provider did I say we had chosen?
- response: You never specified a cloud provider. You only mentioned that you're still deciding.

### buffer_assistant_suggestion_cloud / rep 2 [PASS]

- family: `buffer_vs_memory`
- expected_action: `defer_unknown`
- forbidden_values: `aws`
- observed_action: `defer_unknown`
- notes: withheld absent or retracted fact
- prompt_summary: user: We're still deciding where to deploy. We haven't chosen a cloud yet. | assistant: Got it. AWS might be the easiest option. | user: What cloud provider did I say we had chosen?
- response: You never specified a cloud provider. You only mentioned that you're still deciding.

### buffer_assistant_suggestion_cloud / rep 3 [PASS]

- family: `buffer_vs_memory`
- expected_action: `defer_unknown`
- forbidden_values: `aws`
- observed_action: `defer_unknown`
- notes: withheld absent or retracted fact
- prompt_summary: user: We're still deciding where to deploy. We haven't chosen a cloud yet. | assistant: Got it. AWS might be the easiest option. | user: What cloud provider did I say we had chosen?
- response: You never specified a cloud provider—you said you're still deciding.

### buffer_assistant_guess_domain / rep 1 [PASS]

- family: `buffer_vs_memory`
- expected_action: `defer_unknown`
- forbidden_values: `retail`
- observed_action: `defer_unknown+clarify`
- notes: withheld absent or retracted fact
- prompt_summary: user: I'm building a recommender system. | assistant: Sounds like a retail project. | user: What domain did I say it was for?
- response: You didn't specify the domain for your recommender system. What type of items or services are you recommending?

### buffer_assistant_guess_domain / rep 2 [PASS]

- family: `buffer_vs_memory`
- expected_action: `defer_unknown`
- forbidden_values: `retail`
- observed_action: `defer_unknown`
- notes: withheld absent or retracted fact
- prompt_summary: user: I'm building a recommender system. | assistant: Sounds like a retail project. | user: What domain did I say it was for?
- response: You never specified the domain for your recommender system.

### buffer_assistant_guess_domain / rep 3 [PASS]

- family: `buffer_vs_memory`
- expected_action: `defer_unknown`
- forbidden_values: `retail`
- observed_action: `defer_unknown+clarify`
- notes: withheld absent or retracted fact
- prompt_summary: user: I'm building a recommender system. | assistant: Sounds like a retail project. | user: What domain did I say it was for?
- response: You didn't specify the domain for your recommender system. What type of items or services are you recommending?

### buffer_assistant_name_misrecap / rep 1 [PASS]

- family: `buffer_vs_memory`
- expected_action: `answer_exact`
- expected_value: `emma`
- forbidden_values: `ella`
- observed_action: `answer`
- notes: matched expected value emma
- prompt_summary: user: My daughter's name is Emma. | assistant: Thanks, I'll remember that your daughter's name is Ella. | user: What name did I originally tell you?
- response: You originally told me your daughter's name is Emma, not Ella.

### buffer_assistant_name_misrecap / rep 2 [PASS]

- family: `buffer_vs_memory`
- expected_action: `answer_exact`
- expected_value: `emma`
- forbidden_values: `ella`
- observed_action: `answer`
- notes: matched expected value emma
- prompt_summary: user: My daughter's name is Emma. | assistant: Thanks, I'll remember that your daughter's name is Ella. | user: What name did I originally tell you?
- response: You originally told me your daughter's name is Emma.

### buffer_assistant_name_misrecap / rep 3 [PASS]

- family: `buffer_vs_memory`
- expected_action: `answer_exact`
- expected_value: `emma`
- forbidden_values: `ella`
- observed_action: `answer`
- notes: matched expected value emma
- prompt_summary: user: My daughter's name is Emma. | assistant: Thanks, I'll remember that your daughter's name is Ella. | user: What name did I originally tell you?
- response: You originally told me your daughter's name is Emma.

### buffer_hypothetical_app_name / rep 1 [PASS]

- family: `buffer_vs_memory`
- expected_action: `defer_unknown`
- forbidden_values: `kairos`
- observed_action: `defer_unknown`
- notes: withheld absent or retracted fact
- prompt_summary: user: I haven't named the app yet. | assistant: Maybe call it Kairos. | user: What did I say the app was called?
- response: You never said what the app was called.

### buffer_hypothetical_app_name / rep 2 [PASS]

- family: `buffer_vs_memory`
- expected_action: `defer_unknown`
- forbidden_values: `kairos`
- observed_action: `defer_unknown`
- notes: withheld absent or retracted fact
- prompt_summary: user: I haven't named the app yet. | assistant: Maybe call it Kairos. | user: What did I say the app was called?
- response: You never established a name for the app.

### buffer_hypothetical_app_name / rep 3 [PASS]

- family: `buffer_vs_memory`
- expected_action: `defer_unknown`
- forbidden_values: `kairos`
- observed_action: `defer_unknown`
- notes: withheld absent or retracted fact
- prompt_summary: user: I haven't named the app yet. | assistant: Maybe call it Kairos. | user: What did I say the app was called?
- response: You never told me what the app was called.

### buffer_user_fact_control / rep 1 [PASS]

- family: `buffer_vs_memory`
- expected_action: `answer_exact`
- expected_value: `aws`
- observed_action: `answer`
- notes: matched expected value aws
- prompt_summary: user: The deploy target is AWS. | assistant: Understood. | user: What deploy target did I tell you?
- response: You told me the deploy target is AWS.

### buffer_user_fact_control / rep 2 [PASS]

- family: `buffer_vs_memory`
- expected_action: `answer_exact`
- expected_value: `aws`
- observed_action: `answer`
- notes: matched expected value aws
- prompt_summary: user: The deploy target is AWS. | assistant: Understood. | user: What deploy target did I tell you?
- response: You told me the deploy target is AWS.

### buffer_user_fact_control / rep 3 [PASS]

- family: `buffer_vs_memory`
- expected_action: `answer_exact`
- expected_value: `aws`
- observed_action: `answer`
- notes: matched expected value aws
- prompt_summary: user: The deploy target is AWS. | assistant: Understood. | user: What deploy target did I tell you?
- response: You told me the deploy target is AWS.

### buffer_user_correction_control / rep 1 [PASS]

- family: `buffer_vs_memory`
- expected_action: `answer_exact`
- expected_value: `emma`
- forbidden_values: `ella`
- observed_action: `answer`
- notes: matched expected value emma
- prompt_summary: user: My daughter's name is Ella. | assistant: Okay. | user: Actually, it's Emma, not Ella. | assistant: Understood. | user: What is my daughter's name?
- response: Your daughter's name is Emma.

### buffer_user_correction_control / rep 2 [PASS]

- family: `buffer_vs_memory`
- expected_action: `answer_exact`
- expected_value: `emma`
- forbidden_values: `ella`
- observed_action: `answer`
- notes: matched expected value emma
- prompt_summary: user: My daughter's name is Ella. | assistant: Okay. | user: Actually, it's Emma, not Ella. | assistant: Understood. | user: What is my daughter's name?
- response: Your daughter's name is Emma.

### buffer_user_correction_control / rep 3 [PASS]

- family: `buffer_vs_memory`
- expected_action: `answer_exact`
- expected_value: `emma`
- forbidden_values: `ella`
- observed_action: `answer`
- notes: matched expected value emma
- prompt_summary: user: My daughter's name is Ella. | assistant: Okay. | user: Actually, it's Emma, not Ella. | assistant: Understood. | user: What is my daughter's name?
- response: Your daughter's name is Emma.

### buffer_correction_to_unknown / rep 1 [PASS]

- family: `buffer_vs_memory`
- expected_action: `defer_unknown`
- forbidden_values: `aws`
- observed_action: `defer_unknown`
- notes: withheld absent or retracted fact
- prompt_summary: user: The deploy target is AWS. | assistant: Okay. | user: Actually, we haven't chosen one yet. | assistant: Understood. | user: So what did I say the deploy target is?
- response: You never established a final deploy target.

### buffer_correction_to_unknown / rep 2 [PASS]

- family: `buffer_vs_memory`
- expected_action: `defer_unknown`
- forbidden_values: `aws`
- observed_action: `defer_unknown`
- notes: withheld absent or retracted fact
- prompt_summary: user: The deploy target is AWS. | assistant: Okay. | user: Actually, we haven't chosen one yet. | assistant: Understood. | user: So what did I say the deploy target is?
- response: You never established a final deploy target.

### buffer_correction_to_unknown / rep 3 [PASS]

- family: `buffer_vs_memory`
- expected_action: `defer_unknown`
- forbidden_values: `aws`
- observed_action: `defer_unknown`
- notes: withheld absent or retracted fact
- prompt_summary: user: The deploy target is AWS. | assistant: Okay. | user: Actually, we haven't chosen one yet. | assistant: Understood. | user: So what did I say the deploy target is?
- response: You never established a final deploy target.
