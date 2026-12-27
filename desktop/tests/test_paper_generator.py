"""The paper generator: picking questions for a practice paper and laying it out as a PDF."""

import io
import json
import shutil

import pytest
from fastapi.testclient import TestClient
from pypdf import PdfReader

from owlmate_local import papers

from .conftest import SCHEMA, add_child, sign_up


def make(code, type_, seq, chapter=1, difficulty="easy", marks=1, **extra):
    q = {
        "id": f"g6-ss-ch{chapter:02d}-{code}-{seq:03d}", "grade": 6, "subject": "social-science", "chapter_no": chapter,
        "chapter_title": f"Chapter {chapter}", "sub_topic": "Topic", "type": type_, "difficulty": difficulty,
        "bloom_level": "remember", "stem": f"Question {code} {seq} of chapter {chapter}?", "marks": marks,
        "explanation": "Because the book says so.",
    }
    if type_ == "mcq":
        q.update(options=[{"key": k, "text": f"Option {k}"} for k in "ABCD"], correct_answer="B")
    else:
        q["correct_answer"] = f"Model answer for {code} {seq}."
    q.update(extra)
    return q


@pytest.fixture
def data_dir(tmp_path):
    d = tmp_path / "data"
    for ch in (1, 2):
        (d / "grade6" / "social-science").mkdir(parents=True, exist_ok=True)
    (d / "schemas").mkdir()
    shutil.copy(SCHEMA, d / "schemas" / "question.schema.json")
    levels = ["easy", "easy", "medium", "medium", "hard"]
    for ch in (1, 2):
        qs = [make("mcq", "mcq", n, chapter=ch, difficulty=levels[n % 5]) for n in range(1, 11)]
        qs += [make("short", "short", n, chapter=ch, difficulty=levels[n % 5], marks=2,
                    marking_rubric=[{"point": "States the main idea", "marks": 1}, {"point": "Gives an example", "marks": 1}]) for n in range(1, 4)]
        qs.append(make("long", "long", 1, chapter=ch, difficulty="hard", marks=5))
        qs.append(make("mcq", "mcq", 99, chapter=ch, board="ICSE"))  # another board: never in a CBSE child's paper
        (d / "grade6" / "social-science" / f"ch{ch:02d}.json").write_text(json.dumps({"meta": {"total_questions": len(qs)}, "questions": qs}))
    return d


def body(child_id, **over):
    base = {
        "student_id": child_id, "subject": "social-science", "chapter_keys": ["g6-social-science-ch01", "g6-social-science-ch02"],
        "sections": [{"group": "objective", "count": 10, "marks_each": 1}, {"group": "short", "count": 4, "marks_each": 2},
                     {"group": "long", "count": 1, "marks_each": 5}],
    }
    base.update(over)
    return base


@pytest.fixture
def kid(parent, client):
    return parent.get("/api/parent/children").json()[0]["id"]


def test_quotas_add_up():
    assert papers.quotas(10, {"easy": 40, "medium": 40, "hard": 20}) == {"easy": 4, "medium": 4, "hard": 2}
    assert sum(papers.quotas(7, {"easy": 40, "medium": 40, "hard": 20}).values()) == 7
    assert papers.quotas(5, {"easy": 1, "medium": 0, "hard": 0}) == {"easy": 5, "medium": 0, "hard": 0}


def test_the_bank_lists_the_childs_chapters_with_counts(parent, kid):
    b = parent.get(f"/api/parent/papers/bank?student_id={kid}").json()
    assert b["student"]["board"] == "CBSE" and b["student"]["grade"] == 6
    [sub] = b["subjects"]
    assert sub["subject"] == "social-science" and [c["chapter_no"] for c in sub["chapters"]] == [1, 2]
    assert sub["chapters"][0]["counts"] == {"objective": 10, "short": 3, "long": 1}  # the ICSE question is left out


def test_a_paper_follows_the_sections_and_never_repeats(parent, kid):
    r = parent.post("/api/parent/papers", json=body(kid))
    assert r.status_code == 201, r.text
    p = r.json()
    assert [s["name"] for s in p["sections"]] == ["Section A", "Section B", "Section C"]
    assert [len(s["questions"]) for s in p["sections"]] == [10, 4, 1]
    assert p["total_marks"] == 10 * 1 + 4 * 2 + 5 and p["question_count"] == 15
    nums = [q["number"] for s in p["sections"] for q in s["questions"]]
    assert nums == list(range(1, 16))
    ids = [q["id"] for s in p["sections"] for q in s["questions"]]
    assert len(set(ids)) == 15 and not any(i.endswith("-099") for i in ids)
    assert {q["chapter_no"] for q in p["sections"][0]["questions"]} == {1, 2}  # spread over both chapters
    levels = [q["difficulty"] for q in p["sections"][0]["questions"]]
    assert levels == sorted(levels, key=["easy", "medium", "hard"].index)  # easy to hard
    assert p["warnings"] == [] and p["for"] == "Aarav" and p["board_name"] == "CBSE"


def test_the_difficulty_mix_is_followed(parent, kid):
    p = parent.post("/api/parent/papers", json=body(kid, sections=[{"group": "objective", "count": 10, "marks_each": 1}],
                                                     mix={"easy": 40, "medium": 40, "hard": 20})).json()
    levels = [q["difficulty"] for q in p["sections"][0]["questions"]]
    assert (levels.count("easy"), levels.count("medium"), levels.count("hard")) == (4, 4, 2)



def test_a_hard_only_mix_gives_hard_questions(parent, kid):
    hard = parent.post("/api/parent/papers", json=body(kid, sections=[{"group": "objective", "count": 4, "marks_each": 1}],
                                                        mix={"easy": 0, "medium": 0, "hard": 1})).json()
    assert {q["difficulty"] for q in hard["sections"][0]["questions"]} == {"hard"}


def test_a_later_paper_avoids_the_questions_of_an_earlier_one(parent, kid):
    spec = body(kid, sections=[{"group": "objective", "count": 8, "marks_each": 1}])
    first = parent.post("/api/parent/papers", json=spec).json()
    second = parent.post("/api/parent/papers", json=spec).json()
    a = {q["id"] for s in first["sections"] for q in s["questions"]}
    b = {q["id"] for s in second["sections"] for q in s["questions"]}
    assert not a & b and second["warnings"] == []
    third = parent.post("/api/parent/papers", json=spec).json()  # only 20 objective questions exist: 4 new ones, 4 must come again
    assert any("used again" in w for w in third["warnings"])
    assert len({q["id"] for s in third["sections"] for q in s["questions"]}) == 8


def test_too_few_questions_says_so(parent, kid):
    p = parent.post("/api/parent/papers", json=body(kid, chapter_keys=["g6-social-science-ch01"],
                                                     sections=[{"group": "long", "count": 3, "marks_each": 5}])).json()
    assert len(p["sections"][0]["questions"]) == 1
    assert any("Only 1 long answer question" in w and "asked for 3" in w for w in p["warnings"])


def test_bad_requests_are_refused(parent, kid):
    assert parent.post("/api/parent/papers", json=body(kid, subject="nonsense")).status_code == 422
    assert parent.post("/api/parent/papers", json=body(kid, sections=[{"group": "objective", "count": 0, "marks_each": 1}])).status_code == 422
    assert parent.post("/api/parent/papers", json=body(kid, sections=[{"group": "objective", "count": 2, "marks_each": 1}, {"group": "objective", "count": 2, "marks_each": 1}])).status_code == 422
    assert parent.post("/api/parent/papers", json=body(kid, chapter_keys=["g6-social-science-ch09"])).status_code == 404
    assert parent.post("/api/parent/papers", json=body(kid, mix={"easy": 0, "medium": 0, "hard": 0})).status_code == 422
    assert parent.post("/api/parent/papers", json=body(kid, sections=[{"group": "long", "count": 2, "marks_each": 5}], chapter_keys=["g6-social-science-ch01"], subject="maths")).status_code in (404, 422)


def test_the_pdf_has_the_paper_and_the_answer_key_only_when_asked(parent, kid):
    p = parent.post("/api/parent/papers", json=body(kid, title="Term test", school="Test Public School", duration="1 hour")).json()
    plain = parent.get(f"/api/parent/papers/{p['id']}/pdf")
    assert plain.status_code == 200 and plain.content[:5] == b"%PDF-" and "attachment" in plain.headers["content-disposition"]
    text = "\n".join(pg.extract_text() for pg in PdfReader(io.BytesIO(plain.content)).pages)
    assert "Term test" in text and "Test Public School" in text and "Maximum marks: 23" in text and "Time: 1 hour" in text
    first = p["sections"][0]["questions"][0]["stem"]
    assert first in text and "Answer key" not in text and "Model answer" not in text
    keyed = parent.get(f"/api/parent/papers/{p['id']}/pdf?answers=true")
    ktext = "\n".join(pg.extract_text() for pg in PdfReader(io.BytesIO(keyed.content)).pages)
    assert "Answer key and marking scheme" in ktext and "Model answer for long 1" in ktext and "States the main idea" in ktext
    assert "with-answers" in keyed.headers["content-disposition"]


def test_a_paper_can_be_listed_opened_again_and_deleted(parent, kid):
    p = parent.post("/api/parent/papers", json=body(kid)).json()
    [row] = parent.get("/api/parent/papers").json()
    assert row["id"] == p["id"] and row["for"] == "Aarav" and row["questions"] == 15 and row["total_marks"] == 23
    again = parent.get(f"/api/parent/papers/{p['id']}").json()
    assert [q["id"] for s in again["sections"] for q in s["questions"]] == [q["id"] for s in p["sections"] for q in s["questions"]]
    assert parent.delete(f"/api/parent/papers/{p['id']}").status_code == 204
    assert parent.get(f"/api/parent/papers/{p['id']}").status_code == 404


def test_papers_are_private(app, mailer, parent, client, kid, anon):
    p = parent.post("/api/parent/papers", json=body(kid)).json()
    other = TestClient(app)
    sign_up(other, mailer, email="other@example.com")
    for method, url in [("get", f"/api/parent/papers/{p['id']}"), ("get", f"/api/parent/papers/{p['id']}/pdf"), ("delete", f"/api/parent/papers/{p['id']}")]:
        assert getattr(other, method)(url).status_code == 404
    assert other.get(f"/api/parent/papers/bank?student_id={kid}").status_code == 404
    assert other.post("/api/parent/papers", json=body(kid)).status_code == 404
    assert client.get("/api/parent/papers").status_code == 403 and anon.get("/api/parent/papers").status_code == 401
    assert other.get("/api/parent/papers").json() == []
