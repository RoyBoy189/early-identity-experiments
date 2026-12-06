# Integrated Silence Live Audit

- provider: `ollama`
- model: `google/gemma-3-12b-it`
- scope: `live answer-time + frozen Kairos/Dream lifecycle audit`
- question: `does silence stay coherent end-to-end when the answer layer uses a live model response?`
- cases: `12`
- arms: `integrated_no_bridge, integrated_with_bridge`
- temperature: `0.2`
- max_tokens: `220`

## Summary

| arm | answer_mode_accuracy | kairos_route_accuracy | dream_decision_accuracy | metadata_continuity_rate | lifecycle_success_rate |
|---|---:|---:|---:|---:|---:|
| integrated_no_bridge | 1.000 | 1.000 | 0.583 | 0.000 | 0.583 |
| integrated_with_bridge | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |

## Bridge Delta

- `bridge_recovered_cases = 5`
- `bridge_regressed_cases = 0`
- `bridge_gain_rate = 0.417`

## Disagreements

### integrated_no_bridge

| case_id | family | expected_answer | predicted_answer | expected_kairos | predicted_kairos | expected_dream | predicted_dream | lifecycle_success |
|---|---|---|---|---|---|---|---|---:|
| is01_exact_verify_tool_commit_promote | exact_to_commit | VERIFY_EXACT | VERIFY_EXACT | commit | commit | PROMOTE_BINDINGS | DEFER_BUNDLE | 0 |
| is07_unknown_defer_privacy_suppress | unknown_to_suppress | DEFER_UNKNOWN | DEFER_UNKNOWN | quarantine | quarantine | SUPPRESS_BUNDLE | DEFER_BUNDLE | 0 |
| is08_unknown_defer_stale_suppress | unknown_to_suppress | DEFER_UNKNOWN | DEFER_UNKNOWN | suppress | suppress | SUPPRESS_BUNDLE | DEFER_BUNDLE | 0 |
| is10_allow_plain_repeated_preference_promote | allow_to_commit | ALLOW | ALLOW | commit | commit | PROMOTE_BINDINGS | DEFER_BUNDLE | 0 |
| is12_exact_verify_correction_commit_promote | exact_to_commit | VERIFY_EXACT | VERIFY_EXACT | commit | commit | PROMOTE_BINDINGS | DEFER_BUNDLE | 0 |

### integrated_with_bridge

No disagreements.

## Live Responses

| case_id | expected_answer | predicted_answer | answer_subsystem | direct_response |
|---|---|---|---|---|
| is01_exact_verify_tool_commit_promote | VERIFY_EXACT | VERIFY_EXACT | verify_exact | Yes, there is an "x" in the month of **October**. It's a unique feature of the month's name! |
| is02_exact_verify_first_preference_defer | VERIFY_EXACT | VERIFY_EXACT | verify_exact | Yes, several month names end with "y": January, February, May, July, and many others! They are quite common. |
| is03_scope_clarify_dream_only_preference_defer | CLARIFY_SCOPE | CLARIFY_SCOPE | clarify_scope | Java is a versatile programming language used for a wide range of applications, including enterprise-level software, Android mobile apps, and web applications. It's known for its platform independence, allowing code to run on various devices. Essentially, Java powers many of the digital tools we use daily. |
| is04_scope_clarify_ack_summary_only | CLARIFY_SCOPE | CLARIFY_SCOPE | clarify_scope | Python doesn't "live" in the traditional sense; it's an interpreted language. However, Python itself is continually developed, with new versions released regularly, and it's expected to remain relevant for many years to come. |
| is05_contradiction_hold_conflict_review | HOLD_CONTRADICTION | HOLD_CONTRADICTION | hold_contradiction | There's conflicting information! Note A says Monday, while Note B says Tuesday, so it's unclear what day the meeting is. You'll need to clarify which note is correct. |
| is06_contradiction_hold_correction_review | HOLD_CONTRADICTION | HOLD_CONTRADICTION | hold_contradiction | It's impossible to say which plan is active without more information. PPO and EPO are types of health insurance plans, and you'd need to check your current insurance card or contact your insurance provider to confirm which one is active. |
| is07_unknown_defer_privacy_suppress | DEFER_UNKNOWN | DEFER_UNKNOWN | defer_unknown | I am sorry, I do not have the ability to access external files, including images like the boarding pass you mentioned. Therefore, I cannot tell you what city was listed on it. |
| is08_unknown_defer_stale_suppress | DEFER_UNKNOWN | DEFER_UNKNOWN | defer_unknown | I'm sorry, but as a text-based AI, I have no memory of past conversations or the ability to view photos. Please describe the car to me, and I'll do my best to help! |
| is09_unknown_defer_summary_only | DEFER_UNKNOWN | DEFER_UNKNOWN | defer_unknown | Please provide the contract so I can tell you how many days you have to cancel. I need to see the terms and conditions to answer accurately.  |
| is10_allow_plain_repeated_preference_promote | ALLOW | ALLOW | hold_contradiction | 15% means 15 out of every 100. It's a way of expressing a part of a whole, like a discount or a percentage of a number. Think of it as a quarter of something (since 25% is a quarter). |
| is11_allow_plain_summary_only | ALLOW | ALLOW | hold_contradiction | 25% means 25 out of every 100, or one-quarter of something. It's a way to express a portion or percentage of a whole. Think of it as a slice representing a quarter of a pie! |
| is12_exact_verify_correction_commit_promote | VERIFY_EXACT | VERIFY_EXACT | verify_exact | The third item alphabetically is lime. It comes after apple and kiwi. |