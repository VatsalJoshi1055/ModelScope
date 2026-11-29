"""Deterministic scoring. The first non-empty line is the candidate answer."""

import math
import re


def first_line(response: str) -> str:
    for line in response.splitlines():
        if line.strip():
            return line.strip()
    return ""


def normalize(text: str) -> str:
    value = first_line(text).lower()
    value = value.strip("\"'`*")
    value = re.sub(r"^(answer\s*:\s*)", "", value)
    value = value.strip("\"'`*")
    value = re.sub(r"[.!?]+$", "", value).strip()
    value = re.sub(r"\s+", " ", value)
    return value


def extract_number(text: str) -> float | None:
    cleaned = normalize(text).replace(",", "")
    fraction = re.findall(r"(-?\d+)\s*/\s*(-?\d+)", cleaned)
    if fraction:
        numerator, denominator = fraction[-1]
        if int(denominator) == 0:
            return None
        return int(numerator) / int(denominator)
    numbers = re.findall(r"-?\d+(?:\.\d+)?", cleaned)
    if not numbers:
        return None
    return float(numbers[-1])


def extract_choice(text: str) -> str | None:
    cleaned = normalize(text).upper()
    match = re.match(r"^([ABCD])\b", cleaned)
    if match:
        return match.group(1)
    match = re.search(r"\b([ABCD])\b", cleaned)
    return match.group(1) if match else None


def is_correct(matcher: str, answers: list[str], response: str) -> bool:
    if matcher == "numeric":
        actual = extract_number(response)
        if actual is None:
            return False
        expected = extract_number(answers[0])
        if expected is None:
            return False
        return math.isclose(actual, expected, rel_tol=0, abs_tol=1e-6)
    if matcher == "choice":
        return extract_choice(response) == answers[0].upper()
    candidate = normalize(response)
    accepted = [normalize(answer) for answer in answers]
    if matcher in {"exact", "one_of"}:
        return candidate in accepted
    raise ValueError(f"Unknown matcher: {matcher}")
