from app.question_bank import CATEGORIES, QUESTIONS
from app.scoring import is_correct


def test_bank_has_fifty_checked_questions():
    assert len(QUESTIONS) == 50
    assert len({item["id"] for item in QUESTIONS}) == 50
    for category_id, _label in CATEGORIES:
        assert sum(item["category"] == category_id for item in QUESTIONS) == 10
    for item in QUESTIONS:
        assert item["answers"]
        assert item["prompt"]
        canonical = item["answers"][0]
        assert is_correct(item["matcher"], item["answers"], canonical)
