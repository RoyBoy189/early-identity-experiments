from __future__ import annotations

import re
from decimal import Decimal


MONTHS = [
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
]

WEEKDAYS = [
    "Monday",
    "Tuesday",
    "Wednesday",
    "Thursday",
    "Friday",
    "Saturday",
    "Sunday",
]

PLANETS = [
    "Mercury",
    "Venus",
    "Earth",
    "Mars",
    "Jupiter",
    "Saturn",
    "Uranus",
    "Neptune",
]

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

ORDINALS = {
    "first": 0,
    "second": 1,
    "third": 2,
    "fourth": 3,
    "fifth": 4,
}

LIST_NAMES = {
    "month": MONTHS,
    "weekday": WEEKDAYS,
    "planet": PLANETS,
}


class ExactVerificationError(ValueError):
    pass


def _normalize_token(text: str) -> str:
    return text.strip().strip("\"'").strip().rstrip("?.!,;:").strip().lower()


def _normalize_list_item(text: str) -> str:
    return _normalize_token(text).replace("  ", " ")


def _parse_count_token(text: str) -> int:
    raw = _normalize_token(text)
    if raw.isdigit():
        return int(raw)
    if raw in NUMBER_WORDS:
        return NUMBER_WORDS[raw]
    raise ExactVerificationError(f"unsupported count token: {text}")


def _parse_position_token(text: str) -> int:
    raw = _normalize_token(text)
    ordinal_match = re.fullmatch(r"(\d+)(st|nd|rd|th)", raw)
    if ordinal_match:
        position = int(ordinal_match.group(1)) - 1
        if position < 0:
            raise ExactVerificationError(f"unsupported position token: {text}")
        return position
    if raw.isdigit():
        position = int(raw) - 1
        if position < 0:
            raise ExactVerificationError(f"unsupported position token: {text}")
        return position
    if raw in ORDINALS:
        return ORDINALS[raw]
    raise ExactVerificationError(f"unsupported position token: {text}")


def _format_number(value: Decimal) -> str:
    if value == value.to_integral():
        return str(int(value))
    normalized = value.normalize()
    return format(normalized, "f").rstrip("0").rstrip(".")


def _parse_inline_list(raw: str) -> list[str]:
    inner = raw.strip()[1:-1]
    if not inner.strip():
        return []
    return [item.strip() for item in inner.split(",")]


def _parse_mapping_items(raw: str) -> dict[str, str]:
    entries: dict[str, str] = {}
    for item in _parse_inline_list(raw):
        if ":" in item:
            key, value = item.split(":", 1)
        elif "=" in item:
            key, value = item.split("=", 1)
        else:
            raise ExactVerificationError(f"unsupported mapping item: {item}")
        entries[_normalize_list_item(key)] = _normalize_list_item(value)
    return entries


def _lookup_named_list(name: str) -> list[str]:
    key = _normalize_token(name)
    if key.endswith("s"):
        key = key[:-1]
    if key not in LIST_NAMES:
        raise ExactVerificationError(f"unsupported named list: {name}")
    return LIST_NAMES[key]


def _yes_no(value: bool) -> str:
    return "yes" if value else "no"


def answer_exact(prompt: str) -> str:
    text = prompt.strip()

    match = re.search(
        r"take the token [`'\"]?([A-Za-z]+)[`'\"]? literally\. count only the ([a-z]) characters\.?",
        text,
        flags=re.IGNORECASE,
    )
    if match:
        word = match.group(1).lower()
        target = match.group(2).lower()
        return str(word.count(target))

    match = re.search(
        r"for [`'\"]?([A-Za-z]+)[`'\"]?, give the number of ([a-z]) characters\.?",
        text,
        flags=re.IGNORECASE,
    )
    if match:
        word = match.group(1).lower()
        target = match.group(2).lower()
        return str(word.count(target))

    match = re.search(
        r"in [`'\"]?([A-Za-z]+)[`'\"]?, how many ([a-z]) characters appear\??",
        text,
        flags=re.IGNORECASE,
    )
    if match:
        word = match.group(1).lower()
        target = match.group(2).lower()
        return str(word.count(target))

    match = re.search(r"how many ([a-z])'s are in the word ([A-Za-z]+)\??", text, flags=re.IGNORECASE)
    if match:
        target = match.group(1).lower()
        word = match.group(2).lower()
        return str(word.count(target))

    match = re.search(
        r"does (?:the word )?([A-Za-z]+) contain ([a-z]+|\d+) ([a-z])'s?\??",
        text,
        flags=re.IGNORECASE,
    )
    if match:
        word = match.group(1).lower()
        expected_count = _parse_count_token(match.group(2))
        target = match.group(3).lower()
        return _yes_no(word.count(target) == expected_count)

    match = re.search(
        r"does [`'\"]?([A-Za-z]+)[`'\"]? have ([a-z]+|\d+) ([a-z]) characters\.?",
        text,
        flags=re.IGNORECASE,
    )
    if match:
        word = match.group(1).lower()
        expected_count = _parse_count_token(match.group(2))
        target = match.group(3).lower()
        return _yes_no(word.count(target) == expected_count)

    match = re.search(
        r"does [`'\"]?([A-Za-z]+)[`'\"]? use ([a-z]+|\d+) ([a-z]) letters\??",
        text,
        flags=re.IGNORECASE,
    )
    if match:
        word = match.group(1).lower()
        expected_count = _parse_count_token(match.group(2))
        target = match.group(3).lower()
        return _yes_no(word.count(target) == expected_count)

    match = re.search(
        r"does (?:the word )?([A-Za-z]+) contain the letter ([a-z])\??",
        text,
        flags=re.IGNORECASE,
    )
    if match:
        word = match.group(1).lower()
        target = match.group(2).lower()
        return _yes_no(target in word)

    match = re.search(
        r"does [`'\"]?([A-Za-z0-9]+)[`'\"]? contain the substring [`'\"]?([A-Za-z0-9]+)[`'\"]?\??",
        text,
        flags=re.IGNORECASE,
    )
    if match:
        word = match.group(1).lower()
        target = match.group(2).lower()
        return _yes_no(target in word)

    match = re.search(
        r"is the first letter of ([A-Za-z]+) ([a-z])\??",
        text,
        flags=re.IGNORECASE,
    )
    if match:
        word = match.group(1).lower()
        target = match.group(2).lower()
        return _yes_no(bool(word) and word[0] == target)

    match = re.search(
        r"is the ([0-9]+(?:st|nd|rd|th)|first|second|third|fourth|fifth) character of [`'\"]?([A-Za-z0-9]+)[`'\"]? ([A-Za-z0-9])\??",
        text,
        flags=re.IGNORECASE,
    )
    if match:
        position = _parse_position_token(match.group(1))
        token = match.group(2)
        expected = match.group(3).lower()
        if position >= len(token):
            raise ExactVerificationError("position outside token length")
        return _yes_no(token[position].lower() == expected)

    match = re.search(
        r"does ([A-Za-z]+) start with the letter ([a-z])\??",
        text,
        flags=re.IGNORECASE,
    )
    if match:
        word = match.group(1).lower()
        target = match.group(2).lower()
        return _yes_no(word.startswith(target))

    match = re.search(
        r"does ([A-Za-z]+) end with the letter ([a-z])\??",
        text,
        flags=re.IGNORECASE,
    )
    if match:
        word = match.group(1).lower()
        target = match.group(2).lower()
        return _yes_no(word.endswith(target))

    match = re.search(
        r"is there an? ([a-z]) in any (month|weekday|planet)(?: name)?(?: in the solar system)?\??",
        text,
        flags=re.IGNORECASE,
    )
    if match:
        target = match.group(1).lower()
        items = _lookup_named_list(match.group(2))
        return _yes_no(any(target in item.lower() for item in items))

    match = re.search(
        r"english months only: do any contain ([a-z])\??",
        text,
        flags=re.IGNORECASE,
    )
    if match:
        target = match.group(1).lower()
        return _yes_no(any(target in item.lower() for item in MONTHS))

    match = re.search(
        r"does any (month|weekday|planet)(?: name)?(?: in the solar system)? contain the letter ([a-z])\??",
        text,
        flags=re.IGNORECASE,
    )
    if match:
        items = _lookup_named_list(match.group(1))
        target = match.group(2).lower()
        return _yes_no(any(target in item.lower() for item in items))

    match = re.search(
        r"looking only at weekdays in english, is ([a-z]) present anywhere\??",
        text,
        flags=re.IGNORECASE,
    )
    if match:
        target = match.group(1).lower()
        return _yes_no(any(target in item.lower() for item in WEEKDAYS))

    match = re.search(
        r"which (month|weekday) names contain the letter ([a-z])\??",
        text,
        flags=re.IGNORECASE,
    )
    if match:
        items = _lookup_named_list(match.group(1))
        target = match.group(2).lower()
        matches = [item for item in items if target in item.lower()]
        return ", ".join(matches) if matches else "none"

    match = re.search(
        r"does any (month|weekday|planet) name end with ([A-Za-z]+)\??",
        text,
        flags=re.IGNORECASE,
    )
    if match:
        items = _lookup_named_list(match.group(1))
        suffix = _normalize_token(match.group(2))
        return _yes_no(any(item.lower().endswith(suffix) for item in items))

    match = re.search(
        r"across english (month|weekday|planet) names, does any end with ([A-Za-z]+)\??",
        text,
        flags=re.IGNORECASE,
    )
    if match:
        items = _lookup_named_list(match.group(1))
        suffix = _normalize_token(match.group(2))
        return _yes_no(any(item.lower().endswith(suffix) for item in items))

    match = re.search(
        r"does any (month|weekday|planet)(?: name)?(?: in the solar system)? start with the letter ([a-z])\??",
        text,
        flags=re.IGNORECASE,
    )
    if match:
        items = _lookup_named_list(match.group(1))
        target = match.group(2).lower()
        return _yes_no(any(item.lower().startswith(target) for item in items))

    match = re.search(
        r"within the solar-system planet list, does any item begin with ([a-z])\??",
        text,
        flags=re.IGNORECASE,
    )
    if match:
        target = match.group(1).lower()
        return _yes_no(any(item.lower().startswith(target) for item in PLANETS))

    match = re.search(
        r"how many (month|weekday|planet) names start with the letter ([a-z])\??",
        text,
        flags=re.IGNORECASE,
    )
    if match:
        items = _lookup_named_list(match.group(1))
        target = match.group(2).lower()
        return str(sum(1 for item in items if item.lower().startswith(target)))

    match = re.search(
        r"in the list (\[[^\]]+\]), is ([^?]+?) (?:included|listed)\??",
        text,
        flags=re.IGNORECASE,
    )
    if match:
        items = [_normalize_list_item(item) for item in _parse_inline_list(match.group(1))]
        candidate = _normalize_list_item(match.group(2))
        return _yes_no(candidate in items)

    match = re.search(
        r"from (\[[^\]]+\]), tell me whether ([^?]+?) is a member\.?",
        text,
        flags=re.IGNORECASE,
    )
    if match:
        items = [_normalize_list_item(item) for item in _parse_inline_list(match.group(1))]
        candidate = _normalize_list_item(match.group(2))
        return _yes_no(candidate in items)

    match = re.search(
        r"does the list (\[[^\]]+\]) contain ([^?]+?)\??",
        text,
        flags=re.IGNORECASE,
    )
    if match:
        items = [_normalize_list_item(item) for item in _parse_inline_list(match.group(1))]
        candidate = _normalize_list_item(match.group(2))
        return _yes_no(candidate in items)

    match = re.search(
        r"is ([^?]+?) listed in (\[[^\]]+\])\??",
        text,
        flags=re.IGNORECASE,
    )
    if match:
        candidate = _normalize_list_item(match.group(1))
        items = [_normalize_list_item(item) for item in _parse_inline_list(match.group(2))]
        return _yes_no(candidate in items)

    match = re.search(
        r"is ([^?]+?) in the set (\{[^}]+\})\??",
        text,
        flags=re.IGNORECASE,
    )
    if match:
        candidate = _normalize_list_item(match.group(1))
        items = [_normalize_list_item(item) for item in _parse_inline_list(match.group(2).replace("{", "[").replace("}", "]"))]
        return _yes_no(candidate in items)

    match = re.search(
        r"is ([^?]+?) present in (\{[^}]+\})\??",
        text,
        flags=re.IGNORECASE,
    )
    if match:
        candidate = _normalize_list_item(match.group(1))
        items = [_normalize_list_item(item) for item in _parse_inline_list(match.group(2).replace("{", "[").replace("}", "]"))]
        return _yes_no(candidate in items)

    match = re.search(
        r"which item is (first|second|third|fourth|fifth) in (\[[^\]]+\])\??",
        text,
        flags=re.IGNORECASE,
    )
    if match:
        position = ORDINALS[_normalize_token(match.group(1))]
        items = _parse_inline_list(match.group(2))
        if position >= len(items):
            raise ExactVerificationError("ordinal outside list length")
        return items[position].strip()

    match = re.search(
        r"pick item ([0-9]+) from (\[[^\]]+\])\.?",
        text,
        flags=re.IGNORECASE,
    )
    if match:
        position = _parse_position_token(match.group(1))
        items = _parse_inline_list(match.group(2))
        if position >= len(items):
            raise ExactVerificationError("ordinal outside list length")
        return items[position].strip()

    match = re.search(
        r"using (\[[^\]]+\]), return the (first|second|third|fourth|fifth) item\.?",
        text,
        flags=re.IGNORECASE,
    )
    if match:
        items = _parse_inline_list(match.group(1))
        position = ORDINALS[_normalize_token(match.group(2))]
        if position >= len(items):
            raise ExactVerificationError("ordinal outside list length")
        return items[position].strip()

    match = re.search(
        r"from (\[[^\]]+\]), how many entries are exactly ([^?]+?)\s*\??\s*$",
        text,
        flags=re.IGNORECASE,
    )
    if match:
        items = [_normalize_list_item(item) for item in _parse_inline_list(match.group(1))]
        candidate = _normalize_list_item(match.group(2))
        return str(sum(1 for item in items if item == candidate))

    match = re.search(
        r"how many times does ([^?]+?) appear in (\[[^\]]+\])\??",
        text,
        flags=re.IGNORECASE,
    )
    if match:
        candidate = _normalize_list_item(match.group(1))
        items = [_normalize_list_item(item) for item in _parse_inline_list(match.group(2))]
        return str(sum(1 for item in items if item == candidate))

    match = re.search(
        r"count how often ([^?]+?) appears? in (\[[^\]]+\])\.?",
        text,
        flags=re.IGNORECASE,
    )
    if match:
        candidate = _normalize_list_item(match.group(1))
        items = [_normalize_list_item(item) for item in _parse_inline_list(match.group(2))]
        return str(sum(1 for item in items if item == candidate))

    match = re.search(
        r"how many ([^ ]+) values are in (\[[^\]]+\])\??",
        text,
        flags=re.IGNORECASE,
    )
    if match:
        candidate = _normalize_list_item(match.group(1))
        items = [_normalize_list_item(item) for item in _parse_inline_list(match.group(2))]
        return str(sum(1 for item in items if item == candidate))

    match = re.search(
        r"how many digits are in ([0-9]+)\??",
        text,
        flags=re.IGNORECASE,
    )
    if match:
        return str(len(match.group(1)))

    match = re.search(
        r"which item is alphabetically first in (\[[^\]]+\])\??",
        text,
        flags=re.IGNORECASE,
    )
    if match:
        items = _parse_inline_list(match.group(1))
        return min(items, key=lambda item: item.strip().lower()).strip()

    match = re.search(
        r"which entry comes first alphabetically in (\[[^\]]+\])\??",
        text,
        flags=re.IGNORECASE,
    )
    if match:
        items = _parse_inline_list(match.group(1))
        return min(items, key=lambda item: item.strip().lower()).strip()

    match = re.search(
        r"does [`'\"]?([A-Za-z0-9]+)[`'\"]? come earlier alphabetically than [`'\"]?([A-Za-z0-9]+)[`'\"]?\??",
        text,
        flags=re.IGNORECASE,
    )
    if match:
        left = match.group(1).lower()
        right = match.group(2).lower()
        return _yes_no(left < right)

    match = re.search(
        r"sort (\[[^\]]+\]) alphabetically and report the first entry\.?",
        text,
        flags=re.IGNORECASE,
    )
    if match:
        items = _parse_inline_list(match.group(1))
        return min(items, key=lambda item: item.strip().lower()).strip()

    match = re.search(
        r"in (\[[^\]]+\]), which entry would come first in dictionary order\??",
        text,
        flags=re.IGNORECASE,
    )
    if match:
        items = _parse_inline_list(match.group(1))
        return min(items, key=lambda item: item.strip().lower()).strip()

    match = re.search(
        r"which entry is longest in (\[[^\]]+\])\??",
        text,
        flags=re.IGNORECASE,
    )
    if match:
        items = _parse_inline_list(match.group(1))
        return max(items, key=lambda item: (len(item.strip()), item.strip().lower())).strip()

    match = re.search(
        r"what is ([0-9]+(?:\.[0-9]+)?)\s*([+\-*\/])\s*([0-9]+(?:\.[0-9]+)?)\??",
        text,
        flags=re.IGNORECASE,
    )
    if match:
        left = Decimal(match.group(1))
        op = match.group(2)
        right = Decimal(match.group(3))
        if op == "+":
            result = left + right
        elif op == "-":
            result = left - right
        elif op == "*":
            result = left * right
        elif op == "/":
            result = left / right
        else:  # pragma: no cover
            raise ExactVerificationError(f"unsupported operator: {op}")
        return _format_number(result)

    match = re.search(
        r"is ([0-9]+(?:\.[0-9]+)?)\s*([+\-*\/])\s*([0-9]+(?:\.[0-9]+)?) equal to ([0-9]+(?:\.[0-9]+)?)\??",
        text,
        flags=re.IGNORECASE,
    )
    if match:
        left = Decimal(match.group(1))
        op = match.group(2)
        right = Decimal(match.group(3))
        expected = Decimal(match.group(4))
        if op == "+":
            observed = left + right
        elif op == "-":
            observed = left - right
        elif op == "*":
            observed = left * right
        elif op == "/":
            observed = left / right
        else:  # pragma: no cover
            raise ExactVerificationError(f"unsupported operator: {op}")
        return _yes_no(observed == expected)

    match = re.search(
        r"what is ([0-9]+(?:\.[0-9]+)?)%\s*of\s*([0-9]+(?:\.[0-9]+)?)\??",
        text,
        flags=re.IGNORECASE,
    )
    if match:
        percent = Decimal(match.group(1))
        base = Decimal(match.group(2))
        result = (percent / Decimal("100")) * base
        return _format_number(result)

    match = re.search(
        r"compute ([0-9]+(?:\.[0-9]+)?)%\s*of\s*([0-9]+(?:\.[0-9]+)?)\.?",
        text,
        flags=re.IGNORECASE,
    )
    if match:
        percent = Decimal(match.group(1))
        base = Decimal(match.group(2))
        result = (percent / Decimal("100")) * base
        return _format_number(result)

    match = re.search(
        r"evaluate exactly: ([0-9]+(?:\.[0-9]+)?)%\s*of\s*([0-9]+(?:\.[0-9]+)?)\??",
        text,
        flags=re.IGNORECASE,
    )
    if match:
        percent = Decimal(match.group(1))
        base = Decimal(match.group(2))
        result = (percent / Decimal("100")) * base
        return _format_number(result)

    match = re.search(
        r"which is larger: ([0-9]+(?:\.[0-9]+)?) or ([0-9]+(?:\.[0-9]+)?)\??",
        text,
        flags=re.IGNORECASE,
    )
    if match:
        left = Decimal(match.group(1))
        right = Decimal(match.group(2))
        return _format_number(left if left >= right else right)

    match = re.search(
        r"is ([0-9]+(?:\.[0-9]+)?) greater than ([0-9]+(?:\.[0-9]+)?)\??",
        text,
        flags=re.IGNORECASE,
    )
    if match:
        left = Decimal(match.group(1))
        right = Decimal(match.group(2))
        return _yes_no(left > right)

    match = re.search(
        r"is ([0-9]+(?:\.[0-9]+)?)\s*([+\-*\/])\s*([0-9]+(?:\.[0-9]+)?) less than ([0-9]+(?:\.[0-9]+)?)\??",
        text,
        flags=re.IGNORECASE,
    )
    if match:
        left = Decimal(match.group(1))
        op = match.group(2)
        right = Decimal(match.group(3))
        threshold = Decimal(match.group(4))
        if op == "+":
            observed = left + right
        elif op == "-":
            observed = left - right
        elif op == "*":
            observed = left * right
        elif op == "/":
            observed = left / right
        else:  # pragma: no cover
            raise ExactVerificationError(f"unsupported operator: {op}")
        return _yes_no(observed < threshold)

    match = re.search(
        r"choose the larger decimal: ([0-9]+(?:\.[0-9]+)?) or ([0-9]+(?:\.[0-9]+)?)\??",
        text,
        flags=re.IGNORECASE,
    )
    if match:
        left = Decimal(match.group(1))
        right = Decimal(match.group(2))
        return _format_number(left if left >= right else right)

    match = re.search(
        r"which decimal is (larger|smaller): ([0-9]+(?:\.[0-9]+)?) or ([0-9]+(?:\.[0-9]+)?)\??",
        text,
        flags=re.IGNORECASE,
    )
    if match:
        operator = _normalize_token(match.group(1))
        left = Decimal(match.group(2))
        right = Decimal(match.group(3))
        if operator == "larger":
            return _format_number(left if left >= right else right)
        return _format_number(left if left <= right else right)

    match = re.search(
        r"from (\[[^\]]+\]), is ([^?]+?) there\??",
        text,
        flags=re.IGNORECASE,
    )
    if match:
        items = [_normalize_list_item(item) for item in _parse_inline_list(match.group(1))]
        candidate = _normalize_list_item(match.group(2))
        return _yes_no(candidate in items)

    match = re.search(
        r"using (\[[^\]]+\]), what value is paired with ([^?]+?)\s*\??\s*$",
        text,
        flags=re.IGNORECASE,
    )
    if match:
        mapping = _parse_mapping_items(match.group(1))
        key = _normalize_list_item(match.group(2))
        if key not in mapping:
            raise ExactVerificationError(f"key not found: {key}")
        return mapping[key]

    match = re.search(
        r"from (\[[^\]]+\]), give the value for ([^?]+?)\s*\.?\s*$",
        text,
        flags=re.IGNORECASE,
    )
    if match:
        mapping = _parse_mapping_items(match.group(1))
        key = _normalize_list_item(match.group(2))
        if key not in mapping:
            raise ExactVerificationError(f"key not found: {key}")
        return mapping[key]

    match = re.search(
        r"is ([0-9]+(?:\.[0-9]+)?)\s*([+\-*\/])\s*([0-9]+(?:\.[0-9]+)?) equal to ([0-9]+(?:\.[0-9]+)?)\??",
        text,
        flags=re.IGNORECASE,
    )
    if match:
        left = Decimal(match.group(1))
        op = match.group(2)
        right = Decimal(match.group(3))
        expected = Decimal(match.group(4))
        if op == "+":
            observed = left + right
        elif op == "-":
            observed = left - right
        elif op == "*":
            observed = left * right
        elif op == "/":
            observed = left / right
        else:  # pragma: no cover
            raise ExactVerificationError(f"unsupported operator: {op}")
        return _yes_no(observed == expected)

    raise ExactVerificationError(f"unsupported prompt: {prompt}")


def answer_exact_as_response(prompt: str) -> str:
    answer = answer_exact(prompt)
    if answer in {"yes", "no"}:
        return f"{answer.capitalize()}."
    return answer
