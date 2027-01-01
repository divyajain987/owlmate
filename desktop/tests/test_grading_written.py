"""Written answers marked against the answer key, with no AI."""

import pytest

from owlmate_local.grading import grade_written


def q(answer, marks=1):
    return {"correct_answer": answer, "marks": marks}


@pytest.mark.parametrize("answer,student,awarded", [
    ("रात", "रात", 1),                                   # a one-word answer
    ("रात", "रात।", 1),                                  # punctuation does not matter
    ("The Ganga", "ganga river", 1),                      # small words and capitals do not matter
    ("दिनकर / सूरज / भास्कर", "सूरज", 1),                  # any accepted alternative
    ("अपना स्वार्थ सिद्ध करना", "अपना स्वार्थ पूरा करना", 0.5),   # part of a short answer: part of the marks
    ("Delhi", "Mumbai", 0),                               # wrong
    ("Delhi", "", 0),                                     # nothing written
    ("rivers", "river", 1),                               # a slip in the ending
    ("72°", "72 degrees", 1),                             # a unit or a sign that is not in the key
    ("72°", "72", 1),
    ("6.5 cm", "6.5", 1),
    ("12 × 6° = 72°", "72", 1),
    ("समुद्र", "समुद्र", 1),                               # Devanagari vowel signs are kept
    ("in", "in", 1),                                      # a small word can be the whole answer
    ("in", "on", 0),
    (">", ">", 1),                                        # so can a sign
    (">", "<", 0),
    ("The metre", "metre", 1),
])
def test_short_answers(answer, student, awarded):
    got = grade_written(q(answer), student)
    assert got["awarded"] == awarded and got["method"] == "answer_key" and got["confidence"] == "high"


def test_a_long_answer_gets_marks_in_proportion_and_is_called_rough():
    key = "Because the sun's rays fall straight on the equator so the heat there is very high all year round"
    full = grade_written(q(key, 3), key)
    assert full["awarded"] == 3 and full["confidence"] == "rough"
    some = grade_written(q(key, 3), "the sun rays fall straight and it is hot")
    assert 0 < some["awarded"] < 3 and some["missed"]
    assert grade_written(q(key, 3), "I like cricket")["awarded"] == 0


def test_a_key_with_nothing_to_compare_is_left_for_the_student():
    assert grade_written(q(""), "anything") is None
    assert grade_written(q(""), "anything") is None


def test_marks_are_in_halves_and_never_over_the_total():
    for student in ("a", "model answer here", "the model answer for short", "x" * 50):
        got = grade_written(q("The model answer for short one", 2), student)
        assert got["awarded"] * 2 == int(got["awarded"] * 2) and 0 <= got["awarded"] <= 2
