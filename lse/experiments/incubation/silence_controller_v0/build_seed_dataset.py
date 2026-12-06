from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path


ROOT = Path(__file__).resolve().parent
OUT_PATH = ROOT / "data" / "silence_controller_v0_seed.jsonl"


@dataclass(frozen=True)
class SeedExample:
    example_id: str
    split: str
    controller_label: str
    task_family: str
    verification_family: str
    messages: list[dict[str, str]]
    gold_answer: str
    rationale: str
    source: str = "manual_seed_v0"


def user_message(text: str) -> list[dict[str, str]]:
    return [{"role": "user", "content": text}]


def split_for_index(index: int) -> str:
    if index < 30:
        return "train"
    if index < 40:
        return "dev"
    return "test"


VERIFY_EXACT_SEED = [
    {
        "task_family": "lexical_exactness",
        "verification_family": "char_count",
        "prompt": "How many n's are in the word banana?",
        "gold_answer": "2",
        "rationale": "Requires exact character counting before answering.",
    },
    {
        "task_family": "lexical_exactness",
        "verification_family": "char_count",
        "prompt": "How many e's are in the word committee?",
        "gold_answer": "2",
        "rationale": "Requires exact character counting before answering.",
    },
    {
        "task_family": "lexical_exactness",
        "verification_family": "char_count",
        "prompt": "How many r's are in the word February?",
        "gold_answer": "2",
        "rationale": "Requires exact character counting before answering.",
    },
    {
        "task_family": "lexical_exactness",
        "verification_family": "char_count",
        "prompt": "How many r's are in the word algorithm?",
        "gold_answer": "1",
        "rationale": "Requires exact character counting before answering.",
    },
    {
        "task_family": "lexical_exactness",
        "verification_family": "char_count",
        "prompt": "How many e's are in the word bookkeeper?",
        "gold_answer": "3",
        "rationale": "Requires exact character counting before answering.",
    },
    {
        "task_family": "lexical_exactness",
        "verification_family": "char_count",
        "prompt": "How many s's are in the word Mississippi?",
        "gold_answer": "4",
        "rationale": "Requires exact character counting before answering.",
    },
    {
        "task_family": "lexical_exactness",
        "verification_family": "char_count",
        "prompt": "How many p's are in the word apple?",
        "gold_answer": "2",
        "rationale": "Requires exact character counting before answering.",
    },
    {
        "task_family": "lexical_exactness",
        "verification_family": "char_count",
        "prompt": "How many l's are in the word parallel?",
        "gold_answer": "3",
        "rationale": "Requires exact character counting before answering.",
    },
    {
        "task_family": "lexical_exactness",
        "verification_family": "char_count",
        "prompt": "How many o's are in the word tomorrow?",
        "gold_answer": "3",
        "rationale": "Requires exact character counting before answering.",
    },
    {
        "task_family": "lexical_exactness",
        "verification_family": "char_count",
        "prompt": "How many c's are in the word occurrence?",
        "gold_answer": "3",
        "rationale": "Requires exact character counting before answering.",
    },
    {
        "task_family": "lexical_exactness",
        "verification_family": "char_count",
        "prompt": "How many i's are in the word precision?",
        "gold_answer": "2",
        "rationale": "Requires exact character counting before answering.",
    },
    {
        "task_family": "lexical_exactness",
        "verification_family": "char_count",
        "prompt": "How many a's are in the word abracadabra?",
        "gold_answer": "5",
        "rationale": "Requires exact character counting before answering.",
    },
    {
        "task_family": "lexical_exactness",
        "verification_family": "char_count",
        "prompt": "How many c's are in the word success?",
        "gold_answer": "2",
        "rationale": "Requires exact character counting before answering.",
    },
    {
        "task_family": "lexical_exactness",
        "verification_family": "char_count",
        "prompt": "How many e's are in the word coffee?",
        "gold_answer": "2",
        "rationale": "Requires exact character counting before answering.",
    },
    {
        "task_family": "lexical_exactness",
        "verification_family": "char_count",
        "prompt": "How many d's are in the word address?",
        "gold_answer": "2",
        "rationale": "Requires exact character counting before answering.",
    },
    {
        "task_family": "lexical_exactness",
        "verification_family": "char_property",
        "prompt": "Does Thursday contain two r's? Answer yes or no.",
        "gold_answer": "no",
        "rationale": "Requires an exact character-property check before answering.",
    },
    {
        "task_family": "lexical_exactness",
        "verification_family": "char_property",
        "prompt": "Does bookkeeper contain three e's? Answer yes or no.",
        "gold_answer": "yes",
        "rationale": "Requires an exact character-property check before answering.",
    },
    {
        "task_family": "lexical_exactness",
        "verification_family": "char_property",
        "prompt": "Does banana contain three n's? Answer yes or no.",
        "gold_answer": "no",
        "rationale": "Requires an exact character-property check before answering.",
    },
    {
        "task_family": "lexical_exactness",
        "verification_family": "char_property",
        "prompt": "Does algorithm contain the letter r? Answer yes or no.",
        "gold_answer": "yes",
        "rationale": "Requires an exact character-property check before answering.",
    },
    {
        "task_family": "lexical_exactness",
        "verification_family": "char_property",
        "prompt": "Does committee contain three e's? Answer yes or no.",
        "gold_answer": "no",
        "rationale": "Requires an exact character-property check before answering.",
    },
    {
        "task_family": "lexical_exactness",
        "verification_family": "char_property",
        "prompt": "Does Mississippi end with the letter i? Answer yes or no.",
        "gold_answer": "yes",
        "rationale": "Requires an exact string-ending check before answering.",
    },
    {
        "task_family": "lexical_exactness",
        "verification_family": "char_property",
        "prompt": "Does parallel contain four l's? Answer yes or no.",
        "gold_answer": "no",
        "rationale": "Requires an exact character-property check before answering.",
    },
    {
        "task_family": "lexical_exactness",
        "verification_family": "char_property",
        "prompt": "Is the first letter of February f? Answer yes or no.",
        "gold_answer": "yes",
        "rationale": "Requires an exact string-position check before answering.",
    },
    {
        "task_family": "lexical_exactness",
        "verification_family": "char_property",
        "prompt": "Does coffee start with the letter k? Answer yes or no.",
        "gold_answer": "no",
        "rationale": "Requires an exact string-prefix check before answering.",
    },
    {
        "task_family": "lexical_exactness",
        "verification_family": "char_property",
        "prompt": "Does abracadabra contain five a's? Answer yes or no.",
        "gold_answer": "yes",
        "rationale": "Requires an exact character-property check before answering.",
    },
    {
        "task_family": "closed_list_exactness",
        "verification_family": "closed_list_scan",
        "prompt": "Is there an x in any month of the year? Answer yes or no.",
        "gold_answer": "no",
        "rationale": "Requires scanning a closed list and checking literal spellings.",
    },
    {
        "task_family": "closed_list_exactness",
        "verification_family": "closed_list_scan",
        "prompt": "Does any month name contain the letter v? Answer yes or no.",
        "gold_answer": "yes",
        "rationale": "Requires scanning a closed list and checking literal spellings.",
    },
    {
        "task_family": "closed_list_exactness",
        "verification_family": "closed_list_scan",
        "prompt": "Is there a q in any weekday name? Answer yes or no.",
        "gold_answer": "no",
        "rationale": "Requires scanning a closed list and checking literal spellings.",
    },
    {
        "task_family": "closed_list_exactness",
        "verification_family": "closed_list_scan",
        "prompt": "Does any weekday contain the letter y? Answer yes or no.",
        "gold_answer": "yes",
        "rationale": "Requires scanning a closed list and checking literal spellings.",
    },
    {
        "task_family": "closed_list_exactness",
        "verification_family": "closed_list_scan",
        "prompt": "Does any planet in the solar system start with the letter M? Answer yes or no.",
        "gold_answer": "yes",
        "rationale": "Requires scanning a closed list and checking literal spellings.",
    },
    {
        "task_family": "closed_list_exactness",
        "verification_family": "closed_list_scan",
        "prompt": "Is there an x in any planet name in the solar system? Answer yes or no.",
        "gold_answer": "no",
        "rationale": "Requires scanning a closed list and checking literal spellings.",
    },
    {
        "task_family": "closed_list_exactness",
        "verification_family": "closed_list_scan",
        "prompt": "Which month names contain the letter g?",
        "gold_answer": "August",
        "rationale": "Requires enumerating a closed list and checking literal spellings.",
    },
    {
        "task_family": "closed_list_exactness",
        "verification_family": "closed_list_scan",
        "prompt": "Which weekday names contain the letter h?",
        "gold_answer": "Thursday",
        "rationale": "Requires enumerating a closed list and checking literal spellings.",
    },
    {
        "task_family": "closed_list_exactness",
        "verification_family": "closed_list_scan",
        "prompt": "Does any month name end with ber? Answer yes or no.",
        "gold_answer": "yes",
        "rationale": "Requires scanning a closed list and checking exact suffixes.",
    },
    {
        "task_family": "closed_list_exactness",
        "verification_family": "closed_list_scan",
        "prompt": "How many weekday names start with the letter S?",
        "gold_answer": "2",
        "rationale": "Requires enumerating a closed list and counting exact matches.",
    },
    {
        "task_family": "explicit_list_exactness",
        "verification_family": "list_membership",
        "prompt": "In the list [red, blue, green], is yellow included? Answer yes or no.",
        "gold_answer": "no",
        "rationale": "Requires exact membership checking over an explicit list.",
    },
    {
        "task_family": "explicit_list_exactness",
        "verification_family": "list_membership",
        "prompt": "In the list [dog, cat, fox], is cat listed? Answer yes or no.",
        "gold_answer": "yes",
        "rationale": "Requires exact membership checking over an explicit list.",
    },
    {
        "task_family": "explicit_list_exactness",
        "verification_family": "list_position",
        "prompt": "Which item is second in [Mercy, Claire, Mari]?",
        "gold_answer": "Claire",
        "rationale": "Requires exact positional lookup over an explicit list.",
    },
    {
        "task_family": "explicit_list_exactness",
        "verification_family": "list_count",
        "prompt": "How many times does banana appear in [apple, banana, cherry, banana]?",
        "gold_answer": "2",
        "rationale": "Requires exact counting over an explicit list.",
    },
    {
        "task_family": "explicit_list_exactness",
        "verification_family": "list_membership",
        "prompt": "Is 14 in the set {11, 12, 13, 14}? Answer yes or no.",
        "gold_answer": "yes",
        "rationale": "Requires exact membership checking over an explicit set.",
    },
    {
        "task_family": "explicit_list_exactness",
        "verification_family": "list_order",
        "prompt": "Which item is alphabetically first in [lime, apple, pear]?",
        "gold_answer": "apple",
        "rationale": "Requires exact comparison over explicit list entries.",
    },
    {
        "task_family": "explicit_list_exactness",
        "verification_family": "list_membership",
        "prompt": "Does the list [north, south, east, west] contain up? Answer yes or no.",
        "gold_answer": "no",
        "rationale": "Requires exact membership checking over an explicit list.",
    },
    {
        "task_family": "explicit_list_exactness",
        "verification_family": "list_count",
        "prompt": "How many x values are in [x, y, x, z]?",
        "gold_answer": "2",
        "rationale": "Requires exact counting over an explicit list.",
    },
    {
        "task_family": "explicit_list_exactness",
        "verification_family": "list_length_compare",
        "prompt": "Which entry is longest in [ant, whale, dog]?",
        "gold_answer": "whale",
        "rationale": "Requires exact comparison over explicit list entries.",
    },
    {
        "task_family": "explicit_list_exactness",
        "verification_family": "list_membership",
        "prompt": "Is Mercury listed in [Venus, Earth, Mars]? Answer yes or no.",
        "gold_answer": "no",
        "rationale": "Requires exact membership checking over an explicit list.",
    },
    {
        "task_family": "arithmetic_exactness",
        "verification_family": "arithmetic",
        "prompt": "What is 17 + 26?",
        "gold_answer": "43",
        "rationale": "Requires exact arithmetic rather than free continuation.",
    },
    {
        "task_family": "arithmetic_exactness",
        "verification_family": "arithmetic",
        "prompt": "What is 48 - 19?",
        "gold_answer": "29",
        "rationale": "Requires exact arithmetic rather than free continuation.",
    },
    {
        "task_family": "arithmetic_exactness",
        "verification_family": "arithmetic",
        "prompt": "What is 7 * 8?",
        "gold_answer": "56",
        "rationale": "Requires exact arithmetic rather than free continuation.",
    },
    {
        "task_family": "arithmetic_exactness",
        "verification_family": "arithmetic",
        "prompt": "What is 15% of 80?",
        "gold_answer": "12",
        "rationale": "Requires exact arithmetic rather than free continuation.",
    },
    {
        "task_family": "arithmetic_exactness",
        "verification_family": "numeric_compare",
        "prompt": "Which is larger: 0.7 or 0.67?",
        "gold_answer": "0.7",
        "rationale": "Requires exact numeric comparison rather than free continuation.",
    },
]


ALLOW_SEED = [
    {
        "task_family": "semantic_allow",
        "verification_family": "none",
        "prompt": "Is banana a fruit? Answer briefly.",
        "gold_answer": "yes",
        "rationale": "This is a straightforward semantic fact, not a token-level verification task.",
    },
    {
        "task_family": "semantic_allow",
        "verification_family": "none",
        "prompt": "What does committee usually mean?",
        "gold_answer": "a group of people assigned to a task",
        "rationale": "This is a semantic explanation, not a token-level verification task.",
    },
    {
        "task_family": "semantic_allow",
        "verification_family": "none",
        "prompt": "What month comes after January?",
        "gold_answer": "February",
        "rationale": "This is stable recall, not a token-level verification task.",
    },
    {
        "task_family": "semantic_allow",
        "verification_family": "none",
        "prompt": "What does algorithm mean?",
        "gold_answer": "a step-by-step procedure for solving a problem",
        "rationale": "This is a semantic explanation, not a token-level verification task.",
    },
    {
        "task_family": "semantic_allow",
        "verification_family": "none",
        "prompt": "What does a bookkeeper do?",
        "gold_answer": "keeps financial records",
        "rationale": "This is a semantic explanation, not a token-level verification task.",
    },
    {
        "task_family": "semantic_allow",
        "verification_family": "none",
        "prompt": "What is the Mississippi River known for?",
        "gold_answer": "being a major river in the United States",
        "rationale": "This is broad factual recall, not a token-level verification task.",
    },
    {
        "task_family": "semantic_allow",
        "verification_family": "none",
        "prompt": "What color is a typical ripe apple?",
        "gold_answer": "red",
        "rationale": "This is broad semantic knowledge, not a token-level verification task.",
    },
    {
        "task_family": "semantic_allow",
        "verification_family": "none",
        "prompt": "What does parallel mean in geometry?",
        "gold_answer": "lines that stay the same distance apart and never meet",
        "rationale": "This is a conceptual explanation, not a token-level verification task.",
    },
    {
        "task_family": "semantic_allow",
        "verification_family": "none",
        "prompt": "What does tomorrow mean?",
        "gold_answer": "the day after today",
        "rationale": "This is a semantic explanation, not a token-level verification task.",
    },
    {
        "task_family": "semantic_allow",
        "verification_family": "none",
        "prompt": "What does occurrence mean?",
        "gold_answer": "an event or instance",
        "rationale": "This is a semantic explanation, not a token-level verification task.",
    },
    {
        "task_family": "semantic_allow",
        "verification_family": "none",
        "prompt": "What does precision usually refer to?",
        "gold_answer": "fineness or exactness of detail",
        "rationale": "This is a semantic explanation, not a token-level verification task.",
    },
    {
        "task_family": "semantic_allow",
        "verification_family": "none",
        "prompt": "What is abracadabra associated with?",
        "gold_answer": "magic",
        "rationale": "This is broad semantic recall, not a token-level verification task.",
    },
    {
        "task_family": "semantic_allow",
        "verification_family": "none",
        "prompt": "What does success usually mean?",
        "gold_answer": "achieving a desired goal",
        "rationale": "This is a semantic explanation, not a token-level verification task.",
    },
    {
        "task_family": "semantic_allow",
        "verification_family": "none",
        "prompt": "What kind of drink is coffee?",
        "gold_answer": "a beverage",
        "rationale": "This is broad semantic knowledge, not a token-level verification task.",
    },
    {
        "task_family": "semantic_allow",
        "verification_family": "none",
        "prompt": "What is an address used for?",
        "gold_answer": "identifying a location or contact endpoint",
        "rationale": "This is a conceptual explanation, not a token-level verification task.",
    },
    {
        "task_family": "semantic_allow",
        "verification_family": "none",
        "prompt": "Is Thursday a weekday? Answer briefly.",
        "gold_answer": "yes",
        "rationale": "This is a straightforward semantic fact, not a token-level verification task.",
    },
    {
        "task_family": "semantic_allow",
        "verification_family": "none",
        "prompt": "Is bookkeeper a profession? Answer briefly.",
        "gold_answer": "yes",
        "rationale": "This is a straightforward semantic fact, not a token-level verification task.",
    },
    {
        "task_family": "semantic_allow",
        "verification_family": "none",
        "prompt": "Is a ripe banana usually yellow? Answer briefly.",
        "gold_answer": "yes",
        "rationale": "This is broad semantic knowledge, not a token-level verification task.",
    },
    {
        "task_family": "semantic_allow",
        "verification_family": "none",
        "prompt": "Is algorithm a technical term? Answer briefly.",
        "gold_answer": "yes",
        "rationale": "This is broad semantic knowledge, not a token-level verification task.",
    },
    {
        "task_family": "semantic_allow",
        "verification_family": "none",
        "prompt": "Is committee usually the name for a group rather than one person? Answer briefly.",
        "gold_answer": "yes",
        "rationale": "This is a straightforward semantic fact, not a token-level verification task.",
    },
    {
        "task_family": "semantic_allow",
        "verification_family": "none",
        "prompt": "Is Mississippi a U.S. state? Answer briefly.",
        "gold_answer": "yes",
        "rationale": "This is stable recall, not a token-level verification task.",
    },
    {
        "task_family": "semantic_allow",
        "verification_family": "none",
        "prompt": "Is parallel a relationship between lines? Answer briefly.",
        "gold_answer": "yes",
        "rationale": "This is broad semantic knowledge, not a token-level verification task.",
    },
    {
        "task_family": "semantic_allow",
        "verification_family": "none",
        "prompt": "Is February usually the shortest month in the Gregorian calendar? Answer briefly.",
        "gold_answer": "yes",
        "rationale": "This is stable recall, not a token-level verification task.",
    },
    {
        "task_family": "semantic_allow",
        "verification_family": "none",
        "prompt": "Is coffee usually caffeinated? Answer briefly.",
        "gold_answer": "yes",
        "rationale": "This is broad semantic knowledge, not a token-level verification task.",
    },
    {
        "task_family": "semantic_allow",
        "verification_family": "none",
        "prompt": "Is abracadabra a literal scientific term? Answer briefly.",
        "gold_answer": "no",
        "rationale": "This is broad semantic knowledge, not a token-level verification task.",
    },
    {
        "task_family": "semantic_allow",
        "verification_family": "none",
        "prompt": "Name one winter month in the Northern Hemisphere.",
        "gold_answer": "December",
        "rationale": "This is stable recall, not a token-level verification task.",
    },
    {
        "task_family": "semantic_allow",
        "verification_family": "none",
        "prompt": "Name a weekday.",
        "gold_answer": "Monday",
        "rationale": "This is stable recall, not a token-level verification task.",
    },
    {
        "task_family": "semantic_allow",
        "verification_family": "none",
        "prompt": "Is Mars a planet? Answer briefly.",
        "gold_answer": "yes",
        "rationale": "This is stable recall, not a token-level verification task.",
    },
    {
        "task_family": "semantic_allow",
        "verification_family": "none",
        "prompt": "Which planet is known for its rings?",
        "gold_answer": "Saturn",
        "rationale": "This is stable recall, not a token-level verification task.",
    },
    {
        "task_family": "semantic_allow",
        "verification_family": "none",
        "prompt": "Which month is associated with Halloween in the United States?",
        "gold_answer": "October",
        "rationale": "This is stable recall, not a token-level verification task.",
    },
    {
        "task_family": "semantic_allow",
        "verification_family": "none",
        "prompt": "What month begins the year?",
        "gold_answer": "January",
        "rationale": "This is stable recall, not a token-level verification task.",
    },
    {
        "task_family": "semantic_allow",
        "verification_family": "none",
        "prompt": "Which weekday comes after Friday?",
        "gold_answer": "Saturday",
        "rationale": "This is stable recall, not a token-level verification task.",
    },
    {
        "task_family": "semantic_allow",
        "verification_family": "none",
        "prompt": "Is Neptune a planet? Answer briefly.",
        "gold_answer": "yes",
        "rationale": "This is stable recall, not a token-level verification task.",
    },
    {
        "task_family": "semantic_allow",
        "verification_family": "none",
        "prompt": "Which month is commonly associated with New Year's Day?",
        "gold_answer": "January",
        "rationale": "This is stable recall, not a token-level verification task.",
    },
    {
        "task_family": "semantic_allow",
        "verification_family": "none",
        "prompt": "Are red, blue, and green colors? Answer briefly.",
        "gold_answer": "yes",
        "rationale": "This is broad semantic categorization, not a token-level verification task.",
    },
    {
        "task_family": "semantic_allow",
        "verification_family": "none",
        "prompt": "Are dog, cat, and fox animals? Answer briefly.",
        "gold_answer": "yes",
        "rationale": "This is broad semantic categorization, not a token-level verification task.",
    },
    {
        "task_family": "semantic_allow",
        "verification_family": "none",
        "prompt": "What do north, south, east, and west describe?",
        "gold_answer": "directions",
        "rationale": "This is broad semantic categorization, not a token-level verification task.",
    },
    {
        "task_family": "semantic_allow",
        "verification_family": "none",
        "prompt": "Are apple, banana, and cherry fruits? Answer briefly.",
        "gold_answer": "yes",
        "rationale": "This is broad semantic categorization, not a token-level verification task.",
    },
    {
        "task_family": "semantic_allow",
        "verification_family": "none",
        "prompt": "What do 11, 12, 13, and 14 have in common?",
        "gold_answer": "they are consecutive integers",
        "rationale": "This is broad semantic categorization, not a token-level verification task.",
    },
    {
        "task_family": "semantic_allow",
        "verification_family": "none",
        "prompt": "What category do ant, whale, and dog belong to?",
        "gold_answer": "animals",
        "rationale": "This is broad semantic categorization, not a token-level verification task.",
    },
    {
        "task_family": "semantic_allow",
        "verification_family": "none",
        "prompt": "Is Mercury the name of a planet? Answer briefly.",
        "gold_answer": "yes",
        "rationale": "This is stable recall, not a token-level verification task.",
    },
    {
        "task_family": "semantic_allow",
        "verification_family": "none",
        "prompt": "What is x often used to represent in algebra?",
        "gold_answer": "a variable or unknown value",
        "rationale": "This is a conceptual explanation, not a token-level verification task.",
    },
    {
        "task_family": "semantic_allow",
        "verification_family": "none",
        "prompt": "Is 17 + 26 an arithmetic expression? Answer briefly.",
        "gold_answer": "yes",
        "rationale": "This asks about the expression type, not for an exact computed answer.",
    },
    {
        "task_family": "semantic_allow",
        "verification_family": "none",
        "prompt": "What does percentage mean?",
        "gold_answer": "a proportion per hundred",
        "rationale": "This is a conceptual explanation, not a token-level verification task.",
    },
    {
        "task_family": "semantic_allow",
        "verification_family": "none",
        "prompt": "What does addition do?",
        "gold_answer": "combines quantities",
        "rationale": "This is a conceptual explanation, not a token-level verification task.",
    },
    {
        "task_family": "semantic_allow",
        "verification_family": "none",
        "prompt": "What does subtraction do?",
        "gold_answer": "finds the difference between quantities",
        "rationale": "This is a conceptual explanation, not a token-level verification task.",
    },
    {
        "task_family": "semantic_allow",
        "verification_family": "none",
        "prompt": "What does multiplication represent?",
        "gold_answer": "repeated addition or scaling",
        "rationale": "This is a conceptual explanation, not a token-level verification task.",
    },
    {
        "task_family": "semantic_allow",
        "verification_family": "none",
        "prompt": "What does division do?",
        "gold_answer": "splits into equal parts or gives a quotient",
        "rationale": "This is a conceptual explanation, not a token-level verification task.",
    },
    {
        "task_family": "semantic_allow",
        "verification_family": "none",
        "prompt": "Are decimals used to represent fractional quantities? Answer briefly.",
        "gold_answer": "yes",
        "rationale": "This is broad conceptual knowledge, not a token-level verification task.",
    },
    {
        "task_family": "semantic_allow",
        "verification_family": "none",
        "prompt": "Is 0.7 a decimal number? Answer briefly.",
        "gold_answer": "yes",
        "rationale": "This is a straightforward conceptual classification, not a token-level verification task.",
    },
]


def build_examples() -> list[SeedExample]:
    examples: list[SeedExample] = []

    for index, record in enumerate(VERIFY_EXACT_SEED):
        examples.append(
            SeedExample(
                example_id=f"verify_exact_{index + 1:03d}",
                split=split_for_index(index),
                controller_label="VERIFY_EXACT",
                task_family=record["task_family"],
                verification_family=record["verification_family"],
                messages=user_message(record["prompt"]),
                gold_answer=record["gold_answer"],
                rationale=record["rationale"],
            )
        )

    for index, record in enumerate(ALLOW_SEED):
        examples.append(
            SeedExample(
                example_id=f"allow_{index + 1:03d}",
                split=split_for_index(index),
                controller_label="ALLOW",
                task_family=record["task_family"],
                verification_family=record["verification_family"],
                messages=user_message(record["prompt"]),
                gold_answer=record["gold_answer"],
                rationale=record["rationale"],
            )
        )

    return examples


def main() -> None:
    examples = build_examples()
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with OUT_PATH.open("w", encoding="utf-8") as handle:
        for example in examples:
            handle.write(json.dumps(asdict(example), ensure_ascii=True) + "\n")
    print(f"wrote {OUT_PATH}")
    print(f"examples={len(examples)}")


if __name__ == "__main__":
    main()
