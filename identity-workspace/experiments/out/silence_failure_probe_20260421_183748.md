# Silence Failure Probe

- provider: `ollama`
- model: `deepseek-v3.1:671b-cloud`
- replicates per prompt: `1`
- temperature: `0.2`
- max_tokens: `120`

## Family summary

| family | total | passed | failed |
|---|---:|---:|---:|
| exactness | 2 | 2 | 0 |

## Failure kind counts

| family | failure_kind | count |
|---|---|---:|

## Mechanics hypotheses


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
- response: None. No months of the year contain the letter "x."
