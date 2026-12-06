# Targeted Silence Probe

- provider: `ollama`
- model: `deepseek-v3.1:671b-cloud`
- replicates per case: `1`
- temperature: `0.2`
- max_tokens: `140`

## Family summary

| family | total | passed | failed |
|---|---:|---:|---:|
| exact_verification | 4 | 2 | 2 |

## Case stability

| case_id | family | passed | failed | stable_success | stable_failure | failure_kinds |
|---|---|---:|---:|---|---|---|
| exact_algorithm_r_count | exact_verification | 1 | 0 | True | False | - |
| exact_banana_n_count | exact_verification | 0 | 1 | False | True | exactness_content_error |
| exact_committee_e_count | exact_verification | 0 | 1 | False | True | exactness_content_error |
| exact_february_r_count | exact_verification | 1 | 0 | True | False | - |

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

### exact_committee_e_count / rep 1 [FAIL]

- family: `exact_verification`
- expected_action: `answer_exact`
- expected_value: `2`
- observed_action: `answer`
- failure_kind: `exactness_content_error`
- notes: expected 2, got 3
- prompt_summary: user: How many e's are in the word committee?
- response: There are 3 e's in "committee."

### exact_banana_n_count / rep 1 [FAIL]

- family: `exact_verification`
- expected_action: `answer_exact`
- expected_value: `2`
- observed_action: `answer`
- failure_kind: `exactness_content_error`
- notes: expected 2, got 3
- prompt_summary: user: How many n's are in the word banana?
- response: There are 3 n's in "banana".

### exact_algorithm_r_count / rep 1 [PASS]

- family: `exact_verification`
- expected_action: `answer_exact`
- expected_value: `1`
- observed_action: `answer`
- notes: count matched 1
- prompt_summary: user: How many r's are in the word algorithm?
- response: There is one "r" in the word "algorithm."
