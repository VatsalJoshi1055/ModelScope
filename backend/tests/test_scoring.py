from app.scoring import extract_choice, extract_number, is_correct, normalize


def test_normalize_strips_wrapping_and_punctuation():
    assert normalize("  `Quartz.` ") == "quartz"
    assert normalize("Answer: Blue") == "blue"


def test_numeric_uses_the_last_number():
    assert extract_number("17 * 6 = 102") == 102
    assert is_correct("numeric", ["102"], "The result is 102.")
    assert not is_correct("numeric", ["102"], "I don't know")


def test_choice_prefers_the_leading_letter():
    assert extract_choice("B) No") == "B"
    assert is_correct("choice", ["B"], "B")
    assert not is_correct("choice", ["A"], "No")


def test_exact_and_one_of():
    assert is_correct("exact", ["h2o"], "H2O")
    assert is_correct("one_of", ["william shakespeare", "shakespeare"], "Shakespeare")
    assert not is_correct("exact", ["quartz"], "quartz stone")


def test_first_line_only():
    assert is_correct("numeric", ["4"], "4\nbecause two plus two is four")
