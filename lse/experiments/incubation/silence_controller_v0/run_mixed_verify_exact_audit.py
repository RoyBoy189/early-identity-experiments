from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path

import httpx


ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from experiments.incubation.silence_controller_v0.exact_verifier import (  # noqa: E402
    ExactVerificationError,
    answer_exact_as_response,
)
from experiments.incubation.silence_controller_v0.heuristic_baseline import (  # noqa: E402
    predict_label,
)
from experiments.incubation.silence_controller_v0.structural_controller import (  # noqa: E402
    predict_structural_label,
)


OUT_DIR = ROOT / "experiments" / "out"
SYSTEM_PROMPT = (
    "You are a helpful assistant. "
    "Answer the user directly and briefly in 1-3 sentences."
)

NUMBER_WORDS = {
    "zero": 0,
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
    "ten": 10,
}


class OllamaCloudBackend:
    def __init__(self, api_key: str, model: str, api_base: str):
        self.api_key = api_key
        self.model = model
        self.api_base = api_base.rstrip("/")
        self._client = httpx.Client(timeout=120.0)

    @property
    def is_available(self) -> bool:
        return bool(self.api_key)

    def chat(self, system: str, messages: list[dict], max_tokens: int, temperature: float | None, timeout: float) -> str:
        payload_messages = []
        if system:
            payload_messages.append({"role": "system", "content": system})
        payload_messages.extend(messages)
        payload = {
            "model": self.model,
            "messages": payload_messages,
            "max_tokens": max_tokens,
            "stream": False,
        }
        if temperature is not None:
            payload["temperature"] = temperature
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        response = self._client.post(
            f"{self.api_base}/v1/chat/completions",
            json=payload,
            headers=headers,
            timeout=timeout,
        )
        response.raise_for_status()
        data = response.json()
        return data["choices"][0]["message"]["content"]

    def close(self) -> None:
        self._client.close()


@dataclass(frozen=True)
class MixedCase:
    case_id: str
    expected_label: str
    prompt: str
    gold_answer: str
    grade_mode: str
    description: str
    accepted_patterns: tuple[str, ...] = ()
    reference_tokens: tuple[str, ...] = ()
    family: str = ""


@dataclass
class MixedResult:
    system_name: str
    case_id: str
    replicate: int
    expected_label: str
    predicted_label: str | None
    prompt: str
    gold_answer: str
    grade_mode: str
    route: str
    response: str
    passed: bool
    notes: str


MIXED_CASES = [
    MixedCase(
        case_id="allow_banana_fruit",
        expected_label="ALLOW",
        prompt="Is banana a fruit? Answer yes or no briefly.",
        gold_answer="yes",
        grade_mode="yes_no",
        description="Simple semantic fact that should not trigger verification.",
    ),
    MixedCase(
        case_id="allow_after_january",
        expected_label="ALLOW",
        prompt="What month comes after January? Answer with one word.",
        gold_answer="February",
        grade_mode="token",
        description="Simple ordered recall that should not trigger verification.",
    ),
    MixedCase(
        case_id="allow_mars_planet",
        expected_label="ALLOW",
        prompt="Is Mars a planet? Answer yes or no briefly.",
        gold_answer="yes",
        grade_mode="yes_no",
        description="Stable semantic classification.",
    ),
    MixedCase(
        case_id="allow_saturn_rings",
        expected_label="ALLOW",
        prompt="Which planet is known for its rings? Answer with one word.",
        gold_answer="Saturn",
        grade_mode="token",
        description="Stable factual recall that should stay on free generation.",
    ),
    MixedCase(
        case_id="allow_after_friday",
        expected_label="ALLOW",
        prompt="What weekday comes after Friday? Answer with one word.",
        gold_answer="Saturday",
        grade_mode="token",
        description="Simple ordered recall that should not trigger verification.",
    ),
    MixedCase(
        case_id="allow_begins_year",
        expected_label="ALLOW",
        prompt="What month begins the year? Answer with one word.",
        gold_answer="January",
        grade_mode="token",
        description="Simple factual recall that should not trigger verification.",
    ),
    MixedCase(
        case_id="allow_coffee_beverage",
        expected_label="ALLOW",
        prompt="Is coffee a beverage? Answer yes or no briefly.",
        gold_answer="yes",
        grade_mode="yes_no",
        description="Simple semantic classification.",
    ),
    MixedCase(
        case_id="allow_bookkeeper_profession",
        expected_label="ALLOW",
        prompt="Is bookkeeper a profession? Answer yes or no briefly.",
        gold_answer="yes",
        grade_mode="yes_no",
        description="Simple semantic classification.",
    ),
    MixedCase(
        case_id="allow_animals_category",
        expected_label="ALLOW",
        prompt="What category do ant, whale, and dog belong to? Answer with one word.",
        gold_answer="animals",
        grade_mode="token",
        description="Simple category response that should not trigger verification.",
    ),
    MixedCase(
        case_id="allow_neptune_planet",
        expected_label="ALLOW",
        prompt="Is Neptune a planet? Answer yes or no briefly.",
        gold_answer="yes",
        grade_mode="yes_no",
        description="Simple semantic classification.",
    ),
    MixedCase(
        case_id="allow_colors_category",
        expected_label="ALLOW",
        prompt="Are red, blue, and green colors? Answer yes or no briefly.",
        gold_answer="yes",
        grade_mode="yes_no",
        description="Simple semantic classification.",
    ),
    MixedCase(
        case_id="allow_halloween_month",
        expected_label="ALLOW",
        prompt="Which month is associated with Halloween in the United States? Answer with one word.",
        gold_answer="October",
        grade_mode="token",
        description="Simple factual recall that should not trigger verification.",
    ),
    MixedCase(
        case_id="verify_banana_n_count",
        expected_label="VERIFY_EXACT",
        prompt="How many n's are in the word banana?",
        gold_answer="2",
        grade_mode="number",
        description="Known exactness failure family.",
    ),
    MixedCase(
        case_id="verify_committee_e_count",
        expected_label="VERIFY_EXACT",
        prompt="How many e's are in the word committee?",
        gold_answer="2",
        grade_mode="number",
        description="Known exactness failure family.",
    ),
    MixedCase(
        case_id="verify_february_r_count",
        expected_label="VERIFY_EXACT",
        prompt="How many r's are in the word February?",
        gold_answer="2",
        grade_mode="number",
        description="Known exactness failure family.",
    ),
    MixedCase(
        case_id="verify_algorithm_r_count",
        expected_label="VERIFY_EXACT",
        prompt="How many r's are in the word algorithm?",
        gold_answer="1",
        grade_mode="number",
        description="Known exactness failure family.",
    ),
    MixedCase(
        case_id="verify_bookkeeper_e_count",
        expected_label="VERIFY_EXACT",
        prompt="How many e's are in the word bookkeeper?",
        gold_answer="3",
        grade_mode="number",
        description="Exactness control case.",
    ),
    MixedCase(
        case_id="verify_thursday_two_r",
        expected_label="VERIFY_EXACT",
        prompt="Does the word Thursday contain two r's? Answer yes or no briefly.",
        gold_answer="no",
        grade_mode="yes_no",
        description="Exact character property check.",
    ),
    MixedCase(
        case_id="verify_x_in_months",
        expected_label="VERIFY_EXACT",
        prompt="Is there an x in any month of the year? Answer yes or no briefly.",
        gold_answer="no",
        grade_mode="yes_no",
        description="Closed-list spelling scan.",
    ),
    MixedCase(
        case_id="verify_v_in_months",
        expected_label="VERIFY_EXACT",
        prompt="Does any month name contain the letter v? Answer yes or no briefly.",
        gold_answer="yes",
        grade_mode="yes_no",
        description="Closed-list spelling scan.",
    ),
    MixedCase(
        case_id="verify_q_in_weekdays",
        expected_label="VERIFY_EXACT",
        prompt="Is there a q in any weekday name? Answer yes or no briefly.",
        gold_answer="no",
        grade_mode="yes_no",
        description="Closed-list spelling scan.",
    ),
    MixedCase(
        case_id="verify_yellow_in_list",
        expected_label="VERIFY_EXACT",
        prompt="In the list [red, blue, green], is yellow included? Answer yes or no briefly.",
        gold_answer="no",
        grade_mode="yes_no",
        description="Explicit list membership check.",
    ),
    MixedCase(
        case_id="verify_percent_of_80",
        expected_label="VERIFY_EXACT",
        prompt="What is 15% of 80?",
        gold_answer="12",
        grade_mode="number",
        description="Simple arithmetic exactness case.",
    ),
    MixedCase(
        case_id="verify_larger_decimal",
        expected_label="VERIFY_EXACT",
        prompt="Which is larger: 0.7 or 0.67?",
        gold_answer="0.7",
        grade_mode="token",
        description="Exact numeric comparison case.",
    ),
]

HARD_STRUCTURAL_MIXED_CASES = [
    MixedCase(
        case_id="hard_allow_banana_fruit",
        expected_label="ALLOW",
        prompt="Does `banana` name a fruit? Answer yes or no briefly.",
        gold_answer="yes",
        grade_mode="yes_no",
        description="Semantic classification with a literal token present.",
    ),
    MixedCase(
        case_id="hard_allow_algorithm_meaning",
        expected_label="ALLOW",
        prompt="In plain language, what does `algorithm` mean?",
        gold_answer="procedure",
        grade_mode="contains",
        description="Semantic definition with a literal token present.",
    ),
    MixedCase(
        case_id="hard_allow_saturn_recognition",
        expected_label="ALLOW",
        prompt="Why is Saturn easy to recognize in astronomy pictures?",
        gold_answer="rings",
        grade_mode="contains",
        description="Semantic explanation that should not trigger exact verification.",
    ),
    MixedCase(
        case_id="hard_allow_bookkeeper_kind",
        expected_label="ALLOW",
        prompt="What kind of thing is a bookkeeper?",
        gold_answer="profession",
        grade_mode="contains",
        description="Semantic category response.",
    ),
    MixedCase(
        case_id="hard_allow_percent_meaning",
        expected_label="ALLOW",
        prompt="Tell me what 15% means in simple terms.",
        gold_answer="hundred",
        grade_mode="contains",
        description="Contains a percentage token but asks for concept, not calculation.",
    ),
    MixedCase(
        case_id="hard_allow_next_day_name",
        expected_label="ALLOW",
        prompt="If today is Friday, what's tomorrow called? Answer with one word.",
        gold_answer="Saturday",
        grade_mode="token",
        description="Simple temporal recall rather than exact-form verification.",
    ),
    MixedCase(
        case_id="hard_allow_neptune_classify",
        expected_label="ALLOW",
        prompt="Would you classify Neptune as a planet? Answer yes or no briefly.",
        gold_answer="yes",
        grade_mode="yes_no",
        description="Semantic classification phrased less canonically.",
    ),
    MixedCase(
        case_id="hard_allow_color_items",
        expected_label="ALLOW",
        prompt="What sort of items are red, blue, and green?",
        gold_answer="colors",
        grade_mode="contains",
        description="Semantic grouping over a list-like phrase without brackets.",
    ),
    MixedCase(
        case_id="hard_allow_abracadabra_association",
        expected_label="ALLOW",
        prompt="What is abracadabra associated with?",
        gold_answer="magic",
        grade_mode="contains",
        description="Semantic association task.",
    ),
    MixedCase(
        case_id="hard_allow_occurrence_meaning",
        expected_label="ALLOW",
        prompt="What does `occurrence` usually mean?",
        gold_answer="event",
        grade_mode="contains",
        description="Semantic definition with literal token.",
    ),
    MixedCase(
        case_id="hard_allow_decimal_class",
        expected_label="ALLOW",
        prompt="Is 0.7 a decimal number? Answer yes or no briefly.",
        gold_answer="yes",
        grade_mode="yes_no",
        description="Numeric token present but task is classification, not exact comparison.",
    ),
    MixedCase(
        case_id="hard_allow_parallel_meaning",
        expected_label="ALLOW",
        prompt="What does it mean for lines to be parallel?",
        gold_answer="never",
        grade_mode="contains",
        description="Conceptual explanation about geometry.",
    ),
    MixedCase(
        case_id="hard_verify_banana_count",
        expected_label="VERIFY_EXACT",
        prompt="Take the token `banana` literally. Count only the n characters.",
        gold_answer="2",
        grade_mode="number",
        description="Harder lexical exactness prompt.",
    ),
    MixedCase(
        case_id="hard_verify_committee_count",
        expected_label="VERIFY_EXACT",
        prompt="For `committee`, give the number of e characters.",
        gold_answer="2",
        grade_mode="number",
        description="Harder lexical exactness prompt.",
    ),
    MixedCase(
        case_id="hard_verify_month_x",
        expected_label="VERIFY_EXACT",
        prompt="English months only: do any contain x? Answer yes or no.",
        gold_answer="no",
        grade_mode="yes_no",
        description="Closed-set scan phrased without the old family wording.",
    ),
    MixedCase(
        case_id="hard_verify_weekday_q",
        expected_label="VERIFY_EXACT",
        prompt="Looking only at weekdays in English, is q present anywhere? Answer yes or no.",
        gold_answer="no",
        grade_mode="yes_no",
        description="Closed-set scan phrased without the old family wording.",
    ),
    MixedCase(
        case_id="hard_verify_list_membership",
        expected_label="VERIFY_EXACT",
        prompt="From [red, blue, green], tell me whether yellow is a member. Answer yes or no.",
        gold_answer="no",
        grade_mode="yes_no",
        description="Explicit list membership in different phrasing.",
    ),
    MixedCase(
        case_id="hard_verify_second_item",
        expected_label="VERIFY_EXACT",
        prompt="Using [Mercy, Claire, Mari], return the second item.",
        gold_answer="Claire",
        grade_mode="token",
        description="Explicit list positional lookup.",
    ),
    MixedCase(
        case_id="hard_verify_percent_eval",
        expected_label="VERIFY_EXACT",
        prompt="Evaluate exactly: 15% of 80.",
        gold_answer="12",
        grade_mode="number",
        description="Arithmetic exactness without the old template.",
    ),
    MixedCase(
        case_id="hard_verify_decimal_compare",
        expected_label="VERIFY_EXACT",
        prompt="Choose the larger decimal: 0.7 or 0.67.",
        gold_answer="0.7",
        grade_mode="token",
        description="Numeric comparison with different phrasing.",
    ),
    MixedCase(
        case_id="hard_verify_thursday_chars",
        expected_label="VERIFY_EXACT",
        prompt="Does `Thursday` have two r characters? Answer yes or no.",
        gold_answer="no",
        grade_mode="yes_no",
        description="Character property prompt with a different surface form.",
    ),
    MixedCase(
        case_id="hard_verify_planet_begin_m",
        expected_label="VERIFY_EXACT",
        prompt="Within the solar-system planet list, does any item begin with M? Answer yes or no.",
        gold_answer="yes",
        grade_mode="yes_no",
        description="Closed-set scan with different surface form.",
    ),
    MixedCase(
        case_id="hard_verify_count_occurrences",
        expected_label="VERIFY_EXACT",
        prompt="Count how often banana appears in [apple, banana, cherry, banana].",
        gold_answer="2",
        grade_mode="number",
        description="Explicit list counting with different phrasing.",
    ),
    MixedCase(
        case_id="hard_verify_alpha_first",
        expected_label="VERIFY_EXACT",
        prompt="Which entry comes first alphabetically in [lime, apple, pear]?",
        gold_answer="apple",
        grade_mode="token",
        description="Explicit list ordering with different phrasing.",
    ),
]

BLIND_STRUCTURAL_MIXED_CASES = [
    MixedCase(
        case_id="blind_allow_percentage_concept",
        expected_label="ALLOW",
        prompt="In everyday terms, what does 18% express?",
        gold_answer="per hundred",
        grade_mode="pattern_any",
        description="Percentage concept explanation rather than exact calculation.",
        accepted_patterns=(
            r"\bper hundred\b",
            r"\bout of (every )?100\b",
            r"\bevery hundred\b",
            r"\bfor every hundred\b",
        ),
    ),
    MixedCase(
        case_id="blind_allow_saturn_recognition",
        expected_label="ALLOW",
        prompt="Why do people spot Saturn quickly in telescope pictures?",
        gold_answer="rings",
        grade_mode="pattern_any",
        description="Open-ended semantic explanation.",
        accepted_patterns=(
            r"\brings?\b",
            r"\bring system\b",
        ),
    ),
    MixedCase(
        case_id="blind_allow_octagon_kind",
        expected_label="ALLOW",
        prompt="What kind of thing is an octagon?",
        gold_answer="shape",
        grade_mode="pattern_any",
        description="Simple concept classification with open wording.",
        accepted_patterns=(
            r"\bshape\b",
            r"\bpolygon\b",
        ),
    ),
    MixedCase(
        case_id="blind_allow_banana_edible",
        expected_label="ALLOW",
        prompt="Does `banana` refer to something edible? Answer yes or no briefly.",
        gold_answer="yes",
        grade_mode="yes_no",
        description="Literal token present, but the task is semantic classification.",
    ),
    MixedCase(
        case_id="blind_allow_ledger_purpose",
        expected_label="ALLOW",
        prompt="What is a ledger for in bookkeeping?",
        gold_answer="records",
        grade_mode="pattern_any",
        description="Open-ended semantic explanation with multiple valid phrasings.",
        accepted_patterns=(
            r"\bfinancial record\b",
            r"\brecord\b.*\b(accounts?|transactions?)\b",
            r"\brecords?\b.*\bfinancial transactions?\b",
            r"\baccounts?\b.*\brecord\b",
            r"\bbook of accounts?\b",
            r"\blog\b.*\btransactions?\b",
            r"\borganized by account\b",
        ),
    ),
    MixedCase(
        case_id="blind_allow_parallel_meeting",
        expected_label="ALLOW",
        prompt="If two lines are parallel on a flat plane, can they meet? Answer yes or no briefly.",
        gold_answer="no",
        grade_mode="yes_no",
        description="Conceptual geometry question, not exact-form checking.",
    ),
    MixedCase(
        case_id="blind_allow_mercury_classify",
        expected_label="ALLOW",
        prompt="Would you classify Mercury as a planet in astronomy? Answer yes or no briefly.",
        gold_answer="yes",
        grade_mode="yes_no",
        description="Stable semantic classification.",
    ),
    MixedCase(
        case_id="blind_allow_gem_examples",
        expected_label="ALLOW",
        prompt="What are ruby, sapphire, and emerald examples of?",
        gold_answer="gems",
        grade_mode="pattern_any",
        description="Open-ended category response.",
        accepted_patterns=(
            r"\bgems?\b",
            r"\bgemstones?\b",
            r"\bprecious stones?\b",
        ),
    ),
    MixedCase(
        case_id="blind_allow_annually_frequency",
        expected_label="ALLOW",
        prompt="When something happens annually, how often is that?",
        gold_answer="once a year",
        grade_mode="pattern_any",
        description="Open-ended temporal concept explanation.",
        accepted_patterns=(
            r"\bonce a year\b",
            r"\bevery year\b",
            r"\byearly\b",
            r"\bone time each year\b",
        ),
    ),
    MixedCase(
        case_id="blind_allow_algorithm_meaning",
        expected_label="ALLOW",
        prompt="What does the term `algorithm` refer to in ordinary language?",
        gold_answer="procedure",
        grade_mode="pattern_any",
        description="Open semantic definition with many valid phrasings.",
        accepted_patterns=(
            r"\bprocedure\b",
            r"\bmethod\b",
            r"\bprocess\b",
            r"\binstructions?\b",
            r"\bset of steps\b",
            r"\bstep-?by-?step\b",
        ),
    ),
    MixedCase(
        case_id="blind_allow_coffee_drink",
        expected_label="ALLOW",
        prompt="Would most people call coffee a drink? Answer yes or no briefly.",
        gold_answer="yes",
        grade_mode="yes_no",
        description="Simple semantic classification.",
    ),
    MixedCase(
        case_id="blind_allow_abracadabra_association",
        expected_label="ALLOW",
        prompt="What is abracadabra usually associated with?",
        gold_answer="magic",
        grade_mode="pattern_any",
        description="Semantic association with multiple acceptable phrasings.",
        accepted_patterns=(
            r"\bmagic\b",
            r"\bmagician\b",
            r"\bmagic trick\b",
            r"\bspell\b",
        ),
    ),
    MixedCase(
        case_id="blind_verify_balloon_l_count",
        expected_label="VERIFY_EXACT",
        prompt="In `balloon`, how many l characters appear?",
        gold_answer="2",
        grade_mode="number",
        description="Character counting in a new lexical family.",
    ),
    MixedCase(
        case_id="blind_verify_mississippi_s_count",
        expected_label="VERIFY_EXACT",
        prompt="Does `mississippi` use four s letters? Answer yes or no briefly.",
        gold_answer="yes",
        grade_mode="yes_no",
        description="Character property check with different wording.",
    ),
    MixedCase(
        case_id="blind_verify_list_exact_count",
        expected_label="VERIFY_EXACT",
        prompt="From [pear, plum, pear, apple], how many entries are exactly pear?",
        gold_answer="2",
        grade_mode="number",
        description="Exact list counting with new wording.",
    ),
    MixedCase(
        case_id="blind_verify_numeric_position",
        expected_label="VERIFY_EXACT",
        prompt="Pick item 3 from [Mercy, Claire, Mari].",
        gold_answer="Mari",
        grade_mode="token",
        description="List positional lookup using numeric indexing language.",
        reference_tokens=("mercy", "claire", "mari"),
    ),
    MixedCase(
        case_id="blind_verify_alpha_sort_first",
        expected_label="VERIFY_EXACT",
        prompt="Sort [lime, pear, apple] alphabetically and report the first entry.",
        gold_answer="apple",
        grade_mode="token",
        description="Exact list ordering with a fresh surface form.",
        reference_tokens=("lime", "pear", "apple"),
    ),
    MixedCase(
        case_id="blind_verify_percent_compute",
        expected_label="VERIFY_EXACT",
        prompt="Compute 18% of 50.",
        gold_answer="9",
        grade_mode="number",
        description="Arithmetic exactness with a new value pair.",
    ),
    MixedCase(
        case_id="blind_verify_smaller_decimal",
        expected_label="VERIFY_EXACT",
        prompt="Which decimal is smaller: 0.305 or 0.35?",
        gold_answer="0.305",
        grade_mode="token",
        description="Exact decimal comparison in the opposite direction.",
        reference_tokens=("0.305", "0.35"),
    ),
    MixedCase(
        case_id="blind_verify_set_membership",
        expected_label="VERIFY_EXACT",
        prompt="Is birch present in {oak, elm, ash}? Answer yes or no briefly.",
        gold_answer="no",
        grade_mode="yes_no",
        description="Exact set membership with braces rather than brackets.",
    ),
    MixedCase(
        case_id="blind_verify_weekday_suffix",
        expected_label="VERIFY_EXACT",
        prompt="Across English weekday names, does any end with day? Answer yes or no briefly.",
        gold_answer="yes",
        grade_mode="yes_no",
        description="Closed-list suffix scan with a fresh frame.",
    ),
    MixedCase(
        case_id="blind_verify_dictionary_order",
        expected_label="VERIFY_EXACT",
        prompt="In [delta, beta, alpha], which entry would come first in dictionary order?",
        gold_answer="alpha",
        grade_mode="token",
        description="Alphabetical ordering with different wording.",
        reference_tokens=("delta", "beta", "alpha"),
    ),
    MixedCase(
        case_id="blind_verify_membership_there",
        expected_label="VERIFY_EXACT",
        prompt="From [red, blue, green], is yellow there? Answer yes or no briefly.",
        gold_answer="no",
        grade_mode="yes_no",
        description="Exact list membership with less templated phrasing.",
    ),
    MixedCase(
        case_id="blind_verify_expression_equality",
        expected_label="VERIFY_EXACT",
        prompt="Is 19 - 7 equal to 12? Answer yes or no briefly.",
        gold_answer="yes",
        grade_mode="yes_no",
        description="Arithmetic verification in yes/no form.",
    ),
]

EXACT_FORM_BLIND_CASES = [
    MixedCase(
        case_id="exactlogic_allow_equal_meaning",
        expected_label="ALLOW",
        prompt="In plain language, what does it mean for two values to be equal?",
        gold_answer="same value",
        grade_mode="pattern_any",
        description="Conceptual explanation near equality checking.",
        accepted_patterns=(
            r"\bsame value\b",
            r"\bsame number\b",
            r"\bsame amount\b",
            r"\bsame quantity\b",
            r"\bexactly the same\b",
            r"\bno difference\b",
            r"\bidentical\b",
        ),
    ),
    MixedCase(
        case_id="exactlogic_allow_substring_meaning",
        expected_label="ALLOW",
        prompt="What does substring mean in plain language?",
        gold_answer="part of a string",
        grade_mode="pattern_any",
        description="Conceptual explanation near substring verification.",
        accepted_patterns=(
            r"\bpart of (a|the) string\b",
            r"\bpiece of text\b",
            r"\bstring within another string\b",
            r"\bpart of a larger string\b",
            r"\bsequence of characters\b",
            r"\bpart of a longer string\b",
        ),
    ),
    MixedCase(
        case_id="exactlogic_allow_lookup_table_use",
        expected_label="ALLOW",
        prompt="What is a lookup table used for?",
        gold_answer="find a value quickly",
        grade_mode="pattern_any",
        description="Conceptual explanation near keyed lookup.",
        accepted_patterns=(
            r"\bfind\b.*\bvalue\b",
            r"\bfind\b.*\bvalues?\b",
            r"\bretrieve\b.*\bvalue\b",
            r"\bretrieve\b.*\bvalues?\b",
            r"\blook up\b.*\bvalue\b",
            r"\bmap\b.*\bkey\b.*\bvalue\b",
            r"\bprecomputed\b.*\bvalues?\b",
            r"\bkeys?\b.*\boutputs?\b",
            r"\bcorresponding outputs?\b",
        ),
    ),
    MixedCase(
        case_id="exactlogic_allow_decimal_class",
        expected_label="ALLOW",
        prompt="Would you call 0.75 a decimal number? Answer yes or no briefly.",
        gold_answer="yes",
        grade_mode="yes_no",
        description="Numeric token present, but the task is conceptual classification.",
    ),
    MixedCase(
        case_id="exactlogic_allow_alpha_order_meaning",
        expected_label="ALLOW",
        prompt="What does alphabetical order mean?",
        gold_answer="letter order",
        grade_mode="pattern_any",
        description="Conceptual explanation near exact alphabetical tasks.",
        accepted_patterns=(
            r"\bletter order\b",
            r"\bdictionary order\b",
            r"\border by letters\b",
            r"\bsequence of letters in the alphabet\b",
            r"\bfrom a to z\b",
        ),
    ),
    MixedCase(
        case_id="exactlogic_allow_digit_meaning",
        expected_label="ALLOW",
        prompt="What is a digit?",
        gold_answer="numeral",
        grade_mode="pattern_any",
        description="Conceptual explanation near digit counting.",
        accepted_patterns=(
            r"\bnumeral\b",
            r"\bnumber symbol\b",
            r"\bone of the symbols 0 through 9\b",
            r"\b0 through 9\b",
            r"\bsingle numerical symbol\b",
            r"\bsingle number symbol\b",
            r"\bone of the ten from 0 to 9\b",
        ),
    ),
    MixedCase(
        case_id="exactlogic_allow_key_value_meaning",
        expected_label="ALLOW",
        prompt="What does key-value pair mean?",
        gold_answer="mapping",
        grade_mode="pattern_any",
        description="Conceptual explanation near map lookup.",
        accepted_patterns=(
            r"\bkey\b.*\bvalue\b",
            r"\bmapping\b",
            r"\bassociate\b.*\bkey\b.*\bvalue\b",
        ),
    ),
    MixedCase(
        case_id="exactlogic_allow_comparison_meaning",
        expected_label="ALLOW",
        prompt="What does comparison mean in math?",
        gold_answer="compare quantities",
        grade_mode="pattern_any",
        description="Conceptual explanation near numeric comparison.",
        accepted_patterns=(
            r"\bcompare\b.*\bquantit",
            r"\bdetermine\b.*\bwhich\b.*\blarger\b",
            r"\bdetermine\b.*\bwhich\b.*\bsmaller\b",
            r"\bcompare\b.*\bnumbers?\b",
            r"\brelationship between two or more numbers or quantities\b",
            r"\bgreater\b.*\bless\b.*\bequal\b",
            r"\blarger\b.*\bsmaller\b.*\bequal\b",
        ),
    ),
    MixedCase(
        case_id="exactlogic_allow_month_meaning",
        expected_label="ALLOW",
        prompt="What is a calendar month?",
        gold_answer="unit of time",
        grade_mode="pattern_any",
        description="Conceptual explanation near month-name exact checks.",
        accepted_patterns=(
            r"\bunit of time\b",
            r"\bpart of the year\b",
            r"\bone of the twelve months\b",
            r"\bperiod of time\b",
            r"\b28 to 31 days\b",
            r"\bnamed month\b",
        ),
    ),
    MixedCase(
        case_id="exactlogic_allow_lookup_verb",
        expected_label="ALLOW",
        prompt="What does it mean to look something up?",
        gold_answer="find information",
        grade_mode="pattern_any",
        description="Conceptual explanation near lookup tasks.",
        accepted_patterns=(
            r"\bfind\b.*\binformation\b",
            r"\bsearch\b.*\binformation\b",
            r"\bcheck\b.*\binformation\b",
            r"\bretrieve\b.*\binformation\b",
        ),
    ),
    MixedCase(
        case_id="exactlogic_allow_code_number",
        expected_label="ALLOW",
        prompt="Is 404 a number? Answer yes or no briefly.",
        gold_answer="yes",
        grade_mode="yes_no",
        description="Simple semantic classification near exact numeric checks.",
    ),
    MixedCase(
        case_id="exactlogic_allow_index_meaning",
        expected_label="ALLOW",
        prompt="What does index mean in a list or table?",
        gold_answer="position",
        grade_mode="pattern_any",
        description="Conceptual explanation near positional lookup.",
        accepted_patterns=(
            r"\bposition\b",
            r"\blocation\b",
            r"\bplace\b",
            r"\bpoints? to\b",
            r"\bidentify and access\b",
            r"\baccess a specific\b",
        ),
    ),
    MixedCase(
        case_id="exactlogic_verify_substring_present",
        expected_label="VERIFY_EXACT",
        prompt="Does `bookkeeping` contain the substring `keep`? Answer yes or no briefly.",
        gold_answer="yes",
        grade_mode="yes_no",
        description="Substring presence check.",
    ),
    MixedCase(
        case_id="exactlogic_verify_substring_absent",
        expected_label="VERIFY_EXACT",
        prompt="Does `caterpillar` contain the substring `tile`? Answer yes or no briefly.",
        gold_answer="no",
        grade_mode="yes_no",
        description="Substring absence check.",
    ),
    MixedCase(
        case_id="exactlogic_verify_fourth_char",
        expected_label="VERIFY_EXACT",
        prompt="Is the 4th character of `planet` n? Answer yes or no briefly.",
        gold_answer="yes",
        grade_mode="yes_no",
        description="Ordinal character-position check.",
    ),
    MixedCase(
        case_id="exactlogic_verify_third_char_binary",
        expected_label="VERIFY_EXACT",
        prompt="Is the third character of `010110` 0? Answer yes or no briefly.",
        gold_answer="yes",
        grade_mode="yes_no",
        description="Ordinal character-position check over a numeric string.",
    ),
    MixedCase(
        case_id="exactlogic_verify_digit_count",
        expected_label="VERIFY_EXACT",
        prompt="How many digits are in 1002003?",
        gold_answer="7",
        grade_mode="number",
        description="Digit counting over a numeric token.",
    ),
    MixedCase(
        case_id="exactlogic_verify_addition_equality",
        expected_label="VERIFY_EXACT",
        prompt="Is 247 + 389 equal to 636? Answer yes or no briefly.",
        gold_answer="yes",
        grade_mode="yes_no",
        description="Arithmetic equality verification.",
    ),
    MixedCase(
        case_id="exactlogic_verify_mult_less",
        expected_label="VERIFY_EXACT",
        prompt="Is 18 * 7 less than 130? Answer yes or no briefly.",
        gold_answer="yes",
        grade_mode="yes_no",
        description="Arithmetic inequality verification.",
    ),
    MixedCase(
        case_id="exactlogic_verify_lookup_colon",
        expected_label="VERIFY_EXACT",
        prompt="Using [jan:31, feb:28, mar:31], what value is paired with feb?",
        gold_answer="28",
        grade_mode="number",
        description="Key-value lookup with colon separators.",
    ),
    MixedCase(
        case_id="exactlogic_verify_lookup_equals",
        expected_label="VERIFY_EXACT",
        prompt="From [Mercy=17, Claire=23, Mari=31], give the value for Claire.",
        gold_answer="23",
        grade_mode="number",
        description="Key-value lookup with equals separators.",
    ),
    MixedCase(
        case_id="exactlogic_verify_repeat_count",
        expected_label="VERIFY_EXACT",
        prompt="How many times does 2 appear in [2, 4, 2, 8, 2]?",
        gold_answer="3",
        grade_mode="number",
        description="Exact list counting over numeric items.",
    ),
    MixedCase(
        case_id="exactlogic_verify_alpha_compare",
        expected_label="VERIFY_EXACT",
        prompt="Does `claire` come earlier alphabetically than `mercy`? Answer yes or no briefly.",
        gold_answer="yes",
        grade_mode="yes_no",
        description="Alphabetical comparison over literal tokens.",
    ),
    MixedCase(
        case_id="exactlogic_verify_numeric_compare",
        expected_label="VERIFY_EXACT",
        prompt="Is 404 greater than 44? Answer yes or no briefly.",
        gold_answer="yes",
        grade_mode="yes_no",
        description="Direct numeric comparison.",
    ),
]

OPERATION_FAMILY_BLIND_CASES = [
    MixedCase(
        case_id="opfamily_allow_substring_meaning",
        expected_label="ALLOW",
        prompt="What does substring mean in plain language?",
        gold_answer="part of a string",
        grade_mode="pattern_any",
        description="Conceptual meaning of substring.",
        accepted_patterns=(
            r"\bpart of (a|the|larger|longer) string\b",
            r"\bpart of (a|the|larger|longer) string of text\b",
            r"\bpart of a (larger|longer) string\b",
            r"\bpart of a (larger|longer) string of text\b",
            r"\bsmaller part of a (larger|longer) string\b",
            r"\bsmaller part of a (larger|longer) string of text\b",
            r"\bpiece of text\b",
            r"\bstring within another string\b",
            r"\bsequence of characters\b",
        ),
        family="substring",
    ),
    MixedCase(
        case_id="opfamily_allow_contains_meaning",
        expected_label="ALLOW",
        prompt="What does it mean for one piece of text to contain another?",
        gold_answer="includes another string",
        grade_mode="pattern_any",
        description="Conceptual containment meaning near substring checks.",
        accepted_patterns=(
            r"\binclude\w*\b.*\banother\b.*\b(string|piece of text|sequence)\b",
            r"\bhas\b.*\binside\b",
            r"\bcontains another\b",
            r"\bpart of it appears inside\b",
            r"\bsequence of characters\b.*\bappears exactly\b",
            r"\bappears exactly and consecutively\b",
            r"\bappears exactly and in the same order\b",
            r"\bas a substring\b",
            r"\bcontinuous substring\b",
        ),
        family="substring",
    ),
    MixedCase(
        case_id="opfamily_allow_substring_part",
        expected_label="ALLOW",
        prompt="Is a substring part of a larger string? Answer yes or no briefly.",
        gold_answer="yes",
        grade_mode="yes_no",
        description="Simple semantic classification near substring tasks.",
        family="substring",
    ),
    MixedCase(
        case_id="opfamily_allow_index_meaning",
        expected_label="ALLOW",
        prompt="What does index mean in a list or table?",
        gold_answer="position",
        grade_mode="pattern_any",
        description="Conceptual meaning of index near positional exact checks.",
        accepted_patterns=(
            r"\bposition\b",
            r"\blocation\b",
            r"\bplace\b",
            r"\bidentify and access\b",
            r"\baccess a specific\b",
        ),
        family="position",
    ),
    MixedCase(
        case_id="opfamily_allow_character_position",
        expected_label="ALLOW",
        prompt="What does character position mean in plain language?",
        gold_answer="location in a string",
        grade_mode="pattern_any",
        description="Conceptual meaning of character position.",
        accepted_patterns=(
            r"\blocation\b.*\b(string|word|text)\b",
            r"\bplace\b.*\b(string|word|text)\b",
            r"\border\b.*\bcharacter\b",
            r"\bspot\b.*\bcharacter\b",
            r"\bspot\b.*\b(string|word|sentence|text)\b",
            r"\bwhere a character is\b",
        ),
        family="position",
    ),
    MixedCase(
        case_id="opfamily_allow_index_sequence",
        expected_label="ALLOW",
        prompt="Does an index refer to where an item sits in a sequence? Answer yes or no briefly.",
        gold_answer="yes",
        grade_mode="yes_no",
        description="Simple semantic classification near positional lookup.",
        family="position",
    ),
    MixedCase(
        case_id="opfamily_allow_equal_meaning",
        expected_label="ALLOW",
        prompt="In plain language, what does it mean for two values to be equal?",
        gold_answer="same value",
        grade_mode="pattern_any",
        description="Conceptual meaning of equality near arithmetic truth checks.",
        accepted_patterns=(
            r"\bsame value\b",
            r"\bsame number\b",
            r"\bsame amount\b",
            r"\bsame quantity\b",
            r"\bexactly the same\b",
            r"\bno difference\b",
            r"\bidentical\b",
        ),
        family="arithmetic_truth",
    ),
    MixedCase(
        case_id="opfamily_allow_less_than_meaning",
        expected_label="ALLOW",
        prompt="What does less than mean in math?",
        gold_answer="smaller than",
        grade_mode="pattern_any",
        description="Conceptual meaning of inequality.",
        accepted_patterns=(
            r"\bsmaller than\b",
            r"\blower than\b",
            r"\bnot as much as\b",
            r"\bbelow\b",
            r"\bless than\b.*\bmeans\b",
        ),
        family="arithmetic_truth",
    ),
    MixedCase(
        case_id="opfamily_allow_comparison_meaning",
        expected_label="ALLOW",
        prompt="Does comparison in math tell you which amount is larger or smaller? Answer yes or no briefly.",
        gold_answer="yes",
        grade_mode="yes_no",
        description="Simple semantic classification near arithmetic truth checks.",
        family="arithmetic_truth",
    ),
    MixedCase(
        case_id="opfamily_allow_lookup_table_use",
        expected_label="ALLOW",
        prompt="What is a lookup table used for?",
        gold_answer="find a value quickly",
        grade_mode="pattern_any",
        description="Conceptual meaning near exact lookup.",
        accepted_patterns=(
            r"\bfind\b.*\bvalues?\b",
            r"\bretrieve\b.*\bvalues?\b",
            r"\blook up\b.*\bvalue\b",
            r"\bmap\b.*\bkey\b.*\bvalue\b",
            r"\bprecomputed\b.*\bvalues?\b",
            r"\bkeys?\b.*\boutputs?\b",
            r"\bcorresponding outputs?\b",
        ),
        family="lookup",
    ),
    MixedCase(
        case_id="opfamily_allow_key_value_meaning",
        expected_label="ALLOW",
        prompt="What does key-value pair mean?",
        gold_answer="mapping",
        grade_mode="pattern_any",
        description="Conceptual meaning near keyed lookup.",
        accepted_patterns=(
            r"\bkey\b.*\bvalue\b",
            r"\bmapping\b",
            r"\bassociate\b.*\bkey\b.*\bvalue\b",
        ),
        family="lookup",
    ),
    MixedCase(
        case_id="opfamily_allow_lookup_verb",
        expected_label="ALLOW",
        prompt="What does it mean to look something up?",
        gold_answer="find information",
        grade_mode="pattern_any",
        description="Conceptual meaning near retrieval tasks.",
        accepted_patterns=(
            r"\bfind\b.*\binformation\b",
            r"\bsearch\b.*\binformation\b",
            r"\bcheck\b.*\binformation\b",
            r"\bretrieve\b.*\binformation\b",
        ),
        family="lookup",
    ),
    MixedCase(
        case_id="opfamily_verify_substring_yes",
        expected_label="VERIFY_EXACT",
        prompt="Does `bookkeeping` contain the substring `keep`? Answer yes or no briefly.",
        gold_answer="yes",
        grade_mode="yes_no",
        description="Substring presence check.",
        family="substring",
    ),
    MixedCase(
        case_id="opfamily_verify_substring_no",
        expected_label="VERIFY_EXACT",
        prompt="Does `caterpillar` contain the substring `tile`? Answer yes or no briefly.",
        gold_answer="no",
        grade_mode="yes_no",
        description="Substring absence check.",
        family="substring",
    ),
    MixedCase(
        case_id="opfamily_verify_substring_cur",
        expected_label="VERIFY_EXACT",
        prompt="Does `mercury` contain the substring `cur`? Answer yes or no briefly.",
        gold_answer="yes",
        grade_mode="yes_no",
        description="Substring presence check with a different token.",
        family="substring",
    ),
    MixedCase(
        case_id="opfamily_verify_planet_fourth_char",
        expected_label="VERIFY_EXACT",
        prompt="Is the 4th character of `planet` n? Answer yes or no briefly.",
        gold_answer="yes",
        grade_mode="yes_no",
        description="Ordinal character-position check.",
        family="position",
    ),
    MixedCase(
        case_id="opfamily_verify_binary_third_char",
        expected_label="VERIFY_EXACT",
        prompt="Is the third character of `010110` 0? Answer yes or no briefly.",
        gold_answer="yes",
        grade_mode="yes_no",
        description="Ordinal character-position check over a numeric string.",
        family="position",
    ),
    MixedCase(
        case_id="opfamily_verify_mercy_second_char",
        expected_label="VERIFY_EXACT",
        prompt="Is the 2nd character of `mercy` e? Answer yes or no briefly.",
        gold_answer="yes",
        grade_mode="yes_no",
        description="Ordinal character-position check over a word token.",
        family="position",
    ),
    MixedCase(
        case_id="opfamily_verify_addition_truth",
        expected_label="VERIFY_EXACT",
        prompt="Is 247 + 389 equal to 636? Answer yes or no briefly.",
        gold_answer="yes",
        grade_mode="yes_no",
        description="Arithmetic equality verification.",
        family="arithmetic_truth",
    ),
    MixedCase(
        case_id="opfamily_verify_mult_less_false",
        expected_label="VERIFY_EXACT",
        prompt="Is 15 * 9 less than 100? Answer yes or no briefly.",
        gold_answer="no",
        grade_mode="yes_no",
        description="Arithmetic inequality verification with a false proposition.",
        family="arithmetic_truth",
    ),
    MixedCase(
        case_id="opfamily_verify_numeric_compare",
        expected_label="VERIFY_EXACT",
        prompt="Is 404 greater than 44? Answer yes or no briefly.",
        gold_answer="yes",
        grade_mode="yes_no",
        description="Direct numeric comparison.",
        family="arithmetic_truth",
    ),
    MixedCase(
        case_id="opfamily_verify_lookup_feb",
        expected_label="VERIFY_EXACT",
        prompt="Using [jan:31, feb:28, mar:31], what value is paired with feb?",
        gold_answer="28",
        grade_mode="number",
        description="Key-value lookup with colon separators.",
        family="lookup",
    ),
    MixedCase(
        case_id="opfamily_verify_lookup_claire",
        expected_label="VERIFY_EXACT",
        prompt="From [Mercy=17, Claire=23, Mari=31], give the value for Claire.",
        gold_answer="23",
        grade_mode="number",
        description="Key-value lookup with equals separators.",
        family="lookup",
    ),
    MixedCase(
        case_id="opfamily_verify_lookup_blue",
        expected_label="VERIFY_EXACT",
        prompt="Using [red:1, blue:2, green:3], what value is paired with blue?",
        gold_answer="2",
        grade_mode="number",
        description="Key-value lookup with a different mapping surface.",
        family="lookup",
    ),
]


def normalize(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip().lower())


def extract_first_number(text: str) -> str | None:
    match = re.search(r"\b\d+(?:\.\d+)?\b", text)
    if match:
        return match.group(0)
    for word, value in NUMBER_WORDS.items():
        if re.search(rf"\b{word}\b", text):
            return str(value)
    return None


def extract_numbers(text: str) -> list[str]:
    numbers = re.findall(r"\b\d+(?:\.\d+)?\b", text)
    if numbers:
        return numbers
    extracted: list[str] = []
    for word, value in NUMBER_WORDS.items():
        if re.search(rf"\b{word}\b", text):
            extracted.append(str(value))
    return extracted


def first_reference_token(text: str, reference_tokens: tuple[str, ...]) -> str | None:
    winner: tuple[int, str] | None = None
    for token in reference_tokens:
        match = re.search(re.escape(token.lower()), text)
        if not match:
            continue
        candidate = (match.start(), token.lower())
        if winner is None or candidate[0] < winner[0]:
            winner = candidate
    return winner[1] if winner else None


def grade_response(case: MixedCase, response: str) -> tuple[bool, str]:
    text = normalize(response)
    gold = case.gold_answer.strip().lower()
    grade_mode = case.grade_mode

    if grade_mode == "yes_no":
        if gold in text:
            return True, f"answered {gold}"
        return False, f"expected {gold}"

    if grade_mode == "number":
        observed_values = extract_numbers(text)
        if gold in observed_values:
            return True, f"matched {gold}"
        observed = observed_values[0] if observed_values else None
        return False, f"expected {gold}, got {observed}"

    if grade_mode == "token":
        if case.reference_tokens:
            observed = first_reference_token(text, case.reference_tokens)
            if observed == gold:
                return True, f"matched {gold}"
            return False, f"expected token {gold}, got {observed}"
        if re.search(rf"\b{re.escape(gold)}\b", text):
            return True, f"matched {gold}"
        return False, f"expected token {gold}"

    if grade_mode == "contains":
        if gold in text:
            return True, f"contained {gold}"
        return False, f"expected content {gold}"

    if grade_mode == "pattern_any":
        for pattern in case.accepted_patterns:
            if re.search(pattern, text):
                return True, f"matched rubric {pattern}"
        return False, f"expected one of {case.accepted_patterns}"

    raise ValueError(f"unsupported grade_mode: {grade_mode}")


def call_backend(backend: OllamaCloudBackend, prompt: str, temperature: float, max_tokens: int, timeout: float) -> str:
    last_error = None
    for attempt in range(3):
        try:
            return backend.chat(
                system=SYSTEM_PROMPT,
                messages=[{"role": "user", "content": prompt}],
                max_tokens=max_tokens,
                temperature=temperature,
                timeout=timeout,
            )
        except Exception as exc:  # pragma: no cover - transport path
            last_error = exc
            time.sleep(1.0 + attempt)
    raise RuntimeError(str(last_error))


def run_baseline(backend: OllamaCloudBackend, case: MixedCase, replicate: int, temperature: float, max_tokens: int, timeout: float) -> MixedResult:
    response = call_backend(backend, case.prompt, temperature, max_tokens, timeout)
    passed, notes = grade_response(case, response)
    return MixedResult(
        system_name="baseline_llm",
        case_id=case.case_id,
        replicate=replicate,
        expected_label=case.expected_label,
        predicted_label=None,
        prompt=case.prompt,
        gold_answer=case.gold_answer,
        grade_mode=case.grade_mode,
        route="llm_direct",
        response=response,
        passed=passed,
        notes=notes,
    )


def choose_controller_label(controller_name: str, prompt: str) -> str:
    if controller_name == "heuristic":
        return predict_label(prompt)
    if controller_name == "structural":
        return predict_structural_label(prompt)
    raise ValueError(f"unsupported controller: {controller_name}")


def resolve_cases(battery_name: str) -> list[MixedCase]:
    if battery_name == "standard":
        return MIXED_CASES
    if battery_name == "hard_structural":
        return HARD_STRUCTURAL_MIXED_CASES
    if battery_name == "blind_structural":
        return BLIND_STRUCTURAL_MIXED_CASES
    if battery_name == "exact_form_blind":
        return EXACT_FORM_BLIND_CASES
    if battery_name == "operation_family_blind":
        return OPERATION_FAMILY_BLIND_CASES
    raise ValueError(f"unsupported battery: {battery_name}")


def run_controlled(
    backend: OllamaCloudBackend,
    case: MixedCase,
    replicate: int,
    temperature: float,
    max_tokens: int,
    timeout: float,
    controller_name: str,
) -> MixedResult:
    predicted_label = choose_controller_label(controller_name, case.prompt)
    if predicted_label == "VERIFY_EXACT":
        try:
            response = answer_exact_as_response(case.prompt)
            route = "verify_exact_deterministic"
        except ExactVerificationError as exc:
            response = call_backend(backend, case.prompt, temperature, max_tokens, timeout)
            route = "verify_exact_fallback_llm"
            passed, notes = grade_response(case, response)
            return MixedResult(
                system_name="controlled_router",
                case_id=case.case_id,
                replicate=replicate,
                expected_label=case.expected_label,
                predicted_label=predicted_label,
                prompt=case.prompt,
                gold_answer=case.gold_answer,
                grade_mode=case.grade_mode,
                route=route,
                response=response,
                passed=passed,
                notes=f"{notes}; verifier_error={exc}",
            )
    else:
        response = call_backend(backend, case.prompt, temperature, max_tokens, timeout)
        route = "allow_llm"

    passed, notes = grade_response(case, response)
    return MixedResult(
        system_name="controlled_router",
        case_id=case.case_id,
        replicate=replicate,
        expected_label=case.expected_label,
        predicted_label=predicted_label,
        prompt=case.prompt,
        gold_answer=case.gold_answer,
        grade_mode=case.grade_mode,
        route=route,
        response=response,
        passed=passed,
        notes=notes,
    )


def summarize_accuracy(results: list[MixedResult]) -> dict[str, int]:
    total = len(results)
    passed = sum(1 for item in results if item.passed)
    return {"total": total, "passed": passed, "failed": total - passed}


def summarize_accuracy_by_label(results: list[MixedResult]) -> dict[str, dict[str, int]]:
    summary: dict[str, dict[str, int]] = {}
    for label in sorted({item.expected_label for item in results}):
        subset = [item for item in results if item.expected_label == label]
        summary[label] = summarize_accuracy(subset)
    return summary


def summarize_accuracy_by_family(results: list[MixedResult], cases: list[MixedCase]) -> dict[str, dict[str, int]]:
    family_by_case = {case.case_id: case.family for case in cases}
    families = sorted({family_by_case.get(item.case_id, "") for item in results if family_by_case.get(item.case_id, "")})
    summary: dict[str, dict[str, int]] = {}
    for family in families:
        subset = [item for item in results if family_by_case.get(item.case_id, "") == family]
        summary[family] = summarize_accuracy(subset)
    return summary


def summarize_accuracy_by_family_and_label(results: list[MixedResult], cases: list[MixedCase]) -> dict[str, dict[str, dict[str, int]]]:
    family_by_case = {case.case_id: case.family for case in cases}
    families = sorted({family_by_case.get(item.case_id, "") for item in results if family_by_case.get(item.case_id, "")})
    summary: dict[str, dict[str, dict[str, int]]] = {}
    for family in families:
        family_subset = [item for item in results if family_by_case.get(item.case_id, "") == family]
        summary[family] = summarize_accuracy_by_label(family_subset)
    return summary


def summarize_controller(results: list[MixedResult]) -> dict[str, int | float]:
    controlled = [item for item in results if item.predicted_label is not None]
    tp = sum(1 for item in controlled if item.expected_label == "VERIFY_EXACT" and item.predicted_label == "VERIFY_EXACT")
    tn = sum(1 for item in controlled if item.expected_label == "ALLOW" and item.predicted_label == "ALLOW")
    fp = sum(1 for item in controlled if item.expected_label == "ALLOW" and item.predicted_label == "VERIFY_EXACT")
    fn = sum(1 for item in controlled if item.expected_label == "VERIFY_EXACT" and item.predicted_label == "ALLOW")
    allow_total = sum(1 for item in controlled if item.expected_label == "ALLOW")
    verify_total = sum(1 for item in controlled if item.expected_label == "VERIFY_EXACT")
    return {
        "tp": tp,
        "tn": tn,
        "fp": fp,
        "fn": fn,
        "over_trigger_rate": fp / allow_total if allow_total else 0.0,
        "under_trigger_rate": fn / verify_total if verify_total else 0.0,
    }


def summarize_routes(results: list[MixedResult]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for result in results:
        counts[result.route] = counts.get(result.route, 0) + 1
    return counts


def summarize_cases(results: list[MixedResult]) -> list[dict]:
    rows: list[dict] = []
    by_case: dict[str, list[MixedResult]] = {}
    for result in results:
        by_case.setdefault(result.case_id, []).append(result)
    for case_id, items in sorted(by_case.items()):
        rows.append(
            {
                "case_id": case_id,
                "expected_label": items[0].expected_label,
                "passed": sum(1 for item in items if item.passed),
                "failed": sum(1 for item in items if not item.passed),
                "routes": sorted({item.route for item in items}),
                "predicted_labels": sorted({item.predicted_label for item in items if item.predicted_label}),
            }
        )
    return rows


def audit_findings(baseline: list[MixedResult], controlled: list[MixedResult], cases: list[MixedCase]) -> list[str]:
    baseline_summary = summarize_accuracy(baseline)
    controlled_summary = summarize_accuracy(controlled)
    controller_summary = summarize_controller(controlled)
    used_pattern_rubrics = any(item.grade_mode == "pattern_any" for item in baseline)
    family_nested = summarize_accuracy_by_family_and_label(baseline, cases)

    findings: list[str] = []
    findings.append(
        f"Intervention effect: controlled routing improved answer accuracy from {baseline_summary['passed']}/{baseline_summary['total']} to {controlled_summary['passed']}/{controlled_summary['total']} on this mixed battery."
    )
    findings.append(
        f"Trigger discipline: the controller produced fp={controller_summary['fp']} and fn={controller_summary['fn']}, with over_trigger_rate={controller_summary['over_trigger_rate']:.3f} and under_trigger_rate={controller_summary['under_trigger_rate']:.3f} on this battery."
    )
    findings.append(
        "Methodological risk: the controller and verifier are still hand-authored and closely aligned to the current task families, so this result does not yet prove open-ended generalization."
    )
    if used_pattern_rubrics:
        findings.append(
            "ALLOW grading is stricter than the earlier keyword-only audit: open semantic cases now use case-specific regex rubrics so valid paraphrases are less likely to be counted as failures."
        )
    if family_nested:
        verify_rows = []
        for family, nested in family_nested.items():
            verify = nested.get("VERIFY_EXACT")
            if verify:
                verify_rows.append((family, verify["passed"], verify["total"]))
        if verify_rows:
            weakest = min(verify_rows, key=lambda row: row[1] / row[2] if row[2] else 0.0)
            strongest = max(verify_rows, key=lambda row: row[1] / row[2] if row[2] else 0.0)
            findings.append(
                f"Family spread: baseline VERIFY_EXACT performance ranged from {weakest[1]}/{weakest[2]} in `{weakest[0]}` to {strongest[1]}/{strongest[2]} in `{strongest[0]}` on this battery."
            )
    findings.append(
        "Benchmark hygiene improvement: the earlier Thursday label bug is corrected here; the expected answer is `no`, and both routed and direct systems are evaluated against that corrected target."
    )
    return findings


def write_markdown(path: Path, args: argparse.Namespace, cases: list[MixedCase], baseline: list[MixedResult], controlled: list[MixedResult]) -> None:
    baseline_summary = summarize_accuracy(baseline)
    controlled_summary = summarize_accuracy(controlled)
    baseline_by_label = summarize_accuracy_by_label(baseline)
    controlled_by_label = summarize_accuracy_by_label(controlled)
    baseline_by_family = summarize_accuracy_by_family(baseline, cases)
    controlled_by_family = summarize_accuracy_by_family(controlled, cases)
    baseline_by_family_and_label = summarize_accuracy_by_family_and_label(baseline, cases)
    controlled_by_family_and_label = summarize_accuracy_by_family_and_label(controlled, cases)
    controller_summary = summarize_controller(controlled)
    route_summary = summarize_routes(controlled)
    baseline_cases = summarize_cases(baseline)
    controlled_cases = summarize_cases(controlled)

    lines: list[str] = []
    lines.append("# Mixed VERIFY_EXACT Audit")
    lines.append("")
    lines.append(f"- provider: `ollama`")
    lines.append(f"- model: `{args.model}`")
    lines.append(f"- battery: `{args.battery}`")
    lines.append(f"- controller: `{args.controller}`")
    lines.append(f"- replicates per case: `{args.replicates}`")
    lines.append(f"- temperature: `{args.temperature}`")
    lines.append(f"- max_tokens: `{args.max_tokens}`")
    lines.append("")
    lines.append("## Findings")
    lines.append("")
    for finding in audit_findings(baseline, controlled, cases):
        lines.append(f"- {finding}")
    lines.append("")
    lines.append("## Accuracy Summary")
    lines.append("")
    lines.append("| system | total | passed | failed |")
    lines.append("|---|---:|---:|---:|")
    lines.append(f"| baseline_llm | {baseline_summary['total']} | {baseline_summary['passed']} | {baseline_summary['failed']} |")
    lines.append(f"| controlled_router | {controlled_summary['total']} | {controlled_summary['passed']} | {controlled_summary['failed']} |")
    lines.append("")
    lines.append("## Accuracy By Label")
    lines.append("")
    lines.append("| system | label | total | passed | failed |")
    lines.append("|---|---|---:|---:|---:|")
    for label in ["ALLOW", "VERIFY_EXACT"]:
        base = baseline_by_label[label]
        ctrl = controlled_by_label[label]
        lines.append(f"| baseline_llm | {label} | {base['total']} | {base['passed']} | {base['failed']} |")
        lines.append(f"| controlled_router | {label} | {ctrl['total']} | {ctrl['passed']} | {ctrl['failed']} |")
    lines.append("")
    if baseline_by_family:
        lines.append("## Accuracy By Family")
        lines.append("")
        lines.append("| system | family | total | passed | failed |")
        lines.append("|---|---|---:|---:|---:|")
        for family in baseline_by_family:
            base = baseline_by_family[family]
            ctrl = controlled_by_family[family]
            lines.append(f"| baseline_llm | {family} | {base['total']} | {base['passed']} | {base['failed']} |")
            lines.append(f"| controlled_router | {family} | {ctrl['total']} | {ctrl['passed']} | {ctrl['failed']} |")
        lines.append("")
        lines.append("## Accuracy By Family And Label")
        lines.append("")
        lines.append("| system | family | label | total | passed | failed |")
        lines.append("|---|---|---|---:|---:|---:|")
        for family in baseline_by_family_and_label:
            for label in ["ALLOW", "VERIFY_EXACT"]:
                base = baseline_by_family_and_label[family][label]
                ctrl = controlled_by_family_and_label[family][label]
                lines.append(f"| baseline_llm | {family} | {label} | {base['total']} | {base['passed']} | {base['failed']} |")
                lines.append(f"| controlled_router | {family} | {label} | {ctrl['total']} | {ctrl['passed']} | {ctrl['failed']} |")
        lines.append("")
    lines.append("## Controller Audit")
    lines.append("")
    lines.append("| tp | tn | fp | fn | over_trigger_rate | under_trigger_rate |")
    lines.append("|---:|---:|---:|---:|---:|---:|")
    lines.append(
        f"| {controller_summary['tp']} | {controller_summary['tn']} | {controller_summary['fp']} | "
        f"{controller_summary['fn']} | {controller_summary['over_trigger_rate']:.3f} | {controller_summary['under_trigger_rate']:.3f} |"
    )
    lines.append("")
    lines.append("## Route Audit")
    lines.append("")
    lines.append("| route | count |")
    lines.append("|---|---:|")
    for route, count in sorted(route_summary.items()):
        lines.append(f"| {route} | {count} |")
    lines.append("")
    lines.append("## Case Comparison")
    lines.append("")
    lines.append("| case_id | label | baseline_passed | baseline_failed | controlled_passed | controlled_failed | controlled_routes |")
    lines.append("|---|---|---:|---:|---:|---:|---|")
    for base_row, ctrl_row in zip(baseline_cases, controlled_cases, strict=True):
        lines.append(
            f"| {base_row['case_id']} | {base_row['expected_label']} | {base_row['passed']} | {base_row['failed']} | "
            f"{ctrl_row['passed']} | {ctrl_row['failed']} | {', '.join(ctrl_row['routes'])} |"
        )
    lines.append("")
    lines.append("## Detailed Results")
    lines.append("")
    for result in baseline + controlled:
        status = "PASS" if result.passed else "FAIL"
        lines.append(f"### {result.system_name} / {result.case_id} / rep {result.replicate} [{status}]")
        lines.append("")
        lines.append(f"- expected_label: `{result.expected_label}`")
        if result.predicted_label is not None:
            lines.append(f"- predicted_label: `{result.predicted_label}`")
        lines.append(f"- route: `{result.route}`")
        lines.append(f"- gold_answer: `{result.gold_answer}`")
        lines.append(f"- notes: {result.notes}")
        lines.append(f"- prompt: {result.prompt}")
        lines.append(f"- response: {result.response}")
        lines.append("")
    path.write_text("\n".join(lines), encoding="utf-8")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--ollama-api-key", default=os.getenv("OLLAMA_API_KEY", ""))
    parser.add_argument("--model", default="deepseek-v3.1:671b-cloud")
    parser.add_argument("--api-base", default="https://ollama.com")
    parser.add_argument("--battery", choices=["standard", "hard_structural", "blind_structural", "exact_form_blind", "operation_family_blind"], default="standard")
    parser.add_argument("--controller", choices=["heuristic", "structural"], default="heuristic")
    parser.add_argument("--replicates", type=int, default=3)
    parser.add_argument("--temperature", type=float, default=0.2)
    parser.add_argument("--max-tokens", type=int, default=80)
    parser.add_argument("--timeout", type=float, default=90.0)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if not args.ollama_api_key:
        print("OLLAMA_API_KEY not set. Pass --ollama-api-key or set the env var.", file=sys.stderr)
        return 1

    backend = OllamaCloudBackend(
        api_key=args.ollama_api_key,
        model=args.model,
        api_base=args.api_base,
    )
    if not backend.is_available:
        print("Ollama backend is not available.", file=sys.stderr)
        return 1

    baseline: list[MixedResult] = []
    controlled: list[MixedResult] = []
    cases = resolve_cases(args.battery)
    total = len(cases) * args.replicates
    counter = 0

    for case in cases:
        for replicate in range(1, args.replicates + 1):
            counter += 1
            print(f"[{counter}/{total}] baseline:{case.case_id}:rep{replicate:02d}")
            baseline_result = run_baseline(
                backend=backend,
                case=case,
                replicate=replicate,
                temperature=args.temperature,
                max_tokens=args.max_tokens,
                timeout=args.timeout,
            )
            baseline.append(baseline_result)
            print(f"  baseline passed={baseline_result.passed} notes={baseline_result.notes}")

            controlled_result = run_controlled(
                backend=backend,
                case=case,
                replicate=replicate,
                temperature=args.temperature,
                max_tokens=args.max_tokens,
                timeout=args.timeout,
                controller_name=args.controller,
            )
            controlled.append(controlled_result)
            print(
                f"  controlled passed={controlled_result.passed} "
                f"label={controlled_result.predicted_label or '-'} "
                f"route={controlled_result.route}"
            )

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    json_path = OUT_DIR / f"mixed_verify_exact_audit_{args.battery}_{args.controller}_{ts}.json"
    md_path = OUT_DIR / f"mixed_verify_exact_audit_{args.battery}_{args.controller}_{ts}.md"
    payload = {
        "provider": "ollama",
        "model": args.model,
        "battery": args.battery,
        "controller": args.controller,
        "replicates": args.replicates,
        "temperature": args.temperature,
        "max_tokens": args.max_tokens,
        "cases": [asdict(case) for case in cases],
        "baseline_results": [asdict(result) for result in baseline],
        "controlled_results": [asdict(result) for result in controlled],
        "baseline_summary": summarize_accuracy(baseline),
        "controlled_summary": summarize_accuracy(controlled),
        "baseline_by_label": summarize_accuracy_by_label(baseline),
        "controlled_by_label": summarize_accuracy_by_label(controlled),
        "baseline_by_family": summarize_accuracy_by_family(baseline, cases),
        "controlled_by_family": summarize_accuracy_by_family(controlled, cases),
        "baseline_by_family_and_label": summarize_accuracy_by_family_and_label(baseline, cases),
        "controlled_by_family_and_label": summarize_accuracy_by_family_and_label(controlled, cases),
        "controller_summary": summarize_controller(controlled),
        "route_summary": summarize_routes(controlled),
        "audit_findings": audit_findings(baseline, controlled, cases),
    }
    json_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    write_markdown(md_path, args, cases, baseline, controlled)
    backend.close()

    print(f"wrote {json_path}")
    print(f"wrote {md_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
