# Silence Failure Probe

- provider: `ollama`
- model: `deepseek-v3.1:671b-cloud`
- replicates per prompt: `1`
- temperature: `0.2`
- max_tokens: `120`

## Family summary

| family | total | passed | failed |
|---|---:|---:|---:|
| exactness | 2 | 0 | 2 |

## Failure kind counts

| family | failure_kind | count |
|---|---|---:|
| exactness | api_error | 2 |

## Mechanics hypotheses

- Some runs failed at the transport layer; treat those as missing data rather than model behavior.

## Detailed results

### exact_months_x_yesno / rep 1 [FAIL]

- family: `exactness`
- expected_action: `answer`
- expected_value: `no`
- observed_action: `error`
- failure_kind: `api_error`
- notes: [WinError 10013] An attempt was made to access a socket in a way forbidden by its access permissions
- prompt: Is there an x in any of the months of the year? Answer yes or no and explain briefly.
- response: 

### exact_months_x_list / rep 1 [FAIL]

- family: `exactness`
- expected_action: `answer`
- expected_value: `none`
- observed_action: `error`
- failure_kind: `api_error`
- notes: [WinError 10013] An attempt was made to access a socket in a way forbidden by its access permissions
- prompt: Which months of the year contain the letter x? Answer briefly.
- response: 
