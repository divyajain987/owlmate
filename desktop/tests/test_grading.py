import pytest

from owlmate_local.grading import NotGradable, grade

from .conftest import q


def test_mcq_right_and_wrong():
    question = q(1, answer="C")
    assert grade(question, "C") is True
    assert grade(question, "c ") is True
    assert grade(question, "A") is False


def test_true_false():
    question = q(1, type_="true_false", answer="B")
    assert grade(question, "B") is True
    assert grade(question, "A") is False


def test_rejects_unknown_option_and_ai_types():
    with pytest.raises(NotGradable):
        grade(q(1, type_="true_false", answer="B"), "C")
    with pytest.raises(NotGradable):
        grade(q(1, type_="short", answer="text"), "A")
