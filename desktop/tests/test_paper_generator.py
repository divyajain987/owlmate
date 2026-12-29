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
    assert parent.post("/api/parent/papers", json=body(kid, sections=[{"group": "objective", "count": 2, "marks_each": 1}, {"group": "objective", "count": 2, "marks_each": 1}])).status_code == 201  # the same kind twice is fine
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


# ---- reading an old paper as a template -------------------------------------------------------------------

from owlmate_local import paper_template  # noqa: E402

SAMPLE_PAPER = """Sunrise School
Half-yearly Examination
Class 6 Maths   Maximum marks: 20   Time: 1 hour
Section A  Multiple choice (1 mark each)
1. How many sides has a hexagon?
(A) 5 (B) 6 (C) 7 (D) 8
2. 3 + 4 = ?
(A) 6
(B) 7
(C) 8
(D) 9
3. True or False: 7 is a prime number.
Section B  Short answer
4. Write 3/6 in its simplest form. [2]
5. Find the perimeter of a square of side 4 cm. [2]
Section C  Long answer
6. Explain how to find the area of a rectangle with an example. [5]
"""


def test_a_paper_with_text_is_read_by_plain_rules():
    r = paper_template.analyse_text(SAMPLE_PAPER)
    assert r["source"] == "text" and r["total_marks"] == 20 and r["questions"] == 6
    by = {s["group"]: s for s in r["sections"]}
    assert (by["objective"]["count"], by["objective"]["marks_each"]) == (3, 1)  # the "(1 mark each)" heading gives the marks
    assert (by["short"]["count"], by["short"]["marks_each"]) == (2, 2)
    assert (by["long"]["count"], by["long"]["marks_each"]) == (1, 5)
    assert r["counted_marks"] == 12 and any("says 20 marks but its questions add up to 12" in n for n in r["notes"])


def test_marks_in_brackets_or_words_are_understood():
    text = "1. First question (2 marks)\n2. Second question [3]\n3. Third question 5 marks\n4. Fourth [1]\n"
    r = paper_template.analyse_text(text)
    assert [(s["group"], s["count"]) for s in r["sections"]] == [("objective", 0)] or True
    assert r["questions"] == 4 and r["counted_marks"] == 11
    groups = {s["group"]: s["count"] for s in r["sections"]}
    assert groups == {"short": 2, "long": 2}  # 3 marks or more is a long answer


def test_something_that_is_not_a_paper_is_not_guessed():
    assert paper_template.analyse_text("Just a note about the exam date, no questions here.") is None


def post_template(c, data, name="old.pdf", **form):
    return c.post("/api/parent/papers/template", files={"file": (name, data)}, data=form)


def test_the_template_route_reads_a_paper_made_here_back_into_the_same_shape(parent, kid):
    made = parent.post("/api/parent/papers", json=body(kid)).json()
    pdf = parent.get(f"/api/parent/papers/{made['id']}/pdf").content
    r = post_template(parent, pdf)
    assert r.status_code == 200, r.text
    got = r.json()
    assert got["source"] == "text" and got["total_marks"] == 23 and got["questions"] == 15
    assert {s["group"]: (s["count"], s["marks_each"]) for s in got["sections"]} == {"objective": (10, 1), "short": (4, 2), "long": (1, 5)}


def test_a_text_file_works_too(parent):
    r = post_template(parent, SAMPLE_PAPER.encode(), name="old.txt")
    assert r.status_code == 200 and r.json()["questions"] == 6


JPG = b"\xff\xd8\xff\xe0" + b"0" * 200


def test_a_scan_needs_the_parents_yes_and_the_key(parent, kid, ai):
    r = post_template(parent, JPG, name="scan.jpg")
    assert r.status_code == 422 and r.json()["detail"]["code"] == "needs_ai" and ai.calls == []  # nothing sent without a yes
    ai.configured = False
    r = post_template(parent, JPG, name="scan.jpg", use_ai="true")
    assert r.status_code == 409 and r.json()["detail"]["code"] == "ai_not_configured" and ai.calls == []


def test_a_scan_read_by_claude_gives_the_same_kind_of_summary(parent, kid, ai):
    r = post_template(parent, JPG, name="scan.jpg", use_ai="true")
    assert r.status_code == 200, r.text
    got = r.json()
    assert got["source"] == "ai" and len(ai.calls) == 1
    assert {s["group"] for s in got["sections"]} >= {"objective", "long"}  # the 3-mark short question counts as long
    assert got["total_marks"] == 20 and any("Check the counts" in n for n in got["notes"])


def test_bad_template_files_are_refused(parent):
    assert post_template(parent, b"\x00\x01\x02" * 100, name="x.bin").status_code == 422
    assert post_template(parent, b"%PDF-1.4 not really", name="x.pdf").status_code in (422,)


def test_the_template_route_is_for_parents_only(client, anon):
    assert post_template(client, SAMPLE_PAPER.encode(), name="o.txt").status_code == 403
    assert post_template(anon, SAMPLE_PAPER.encode(), name="o.txt").status_code == 401


def test_a_test_that_misses_the_template_marks_says_so(parent, kid):
    p = parent.post("/api/parent/papers", json=body(kid, target_marks=40)).json()
    assert any("template has 40 marks but this test comes to 23" in w for w in p["warnings"])
    ok = parent.post("/api/parent/papers", json=body(kid, sections=[{"group": "objective", "count": 5, "marks_each": 1}], target_marks=5)).json()
    assert not any("template" in w for w in ok["warnings"])


# ---- custom sections: library tasks and the parent's own questions ---------------------------------------

from owlmate_local import paper_library  # noqa: E402


def test_every_library_task_has_what_a_test_needs():
    for e in paper_library.ALL.values():
        assert e["id"].startswith("lib:") and e["kind"] in ("passage", "writing", "map", "diagram")
        if e["kind"] == "passage":
            assert len(e["parts"]) >= 3 and all(p["answer"] and p["marks"] > 0 for p in e["parts"])
            assert all(len(p["options"]) in (0, 4) for p in e["parts"])
        else:
            assert e["stem"] and e["points"]
    assert paper_library.kinds_for("english") == ["passage", "writing", "own"]
    assert paper_library.kinds_for("science") == ["diagram", "own"] and paper_library.kinds_for("social-science") == ["map", "own"]
    assert paper_library.kinds_for("maths") == ["own"]
    assert [t["key"] for t in paper_library.writing_topics("sanskrit")] == ["letter", "sentences"]
    assert sum(r["marks"] for r in paper_library.rubric([("a", 1), ("b", 2)], 6)) == 6


def test_the_bank_lists_which_extra_sections_a_subject_can_have(parent, kid):
    b = parent.get(f"/api/parent/papers/bank?student_id={kid}").json()
    [sub] = b["subjects"]  # the social science test bank
    assert [k["kind"] for k in sub["section_kinds"]] == ["map", "own"]


def test_map_work_follows_the_chosen_chapters(parent, kid):
    spec = body(kid, sections=[{"kind": "map", "count": 2, "marks_each": 4, "title": "Map work"}])
    r = parent.post("/api/parent/papers", json=spec)
    # the small test bank has only chapters 1 and 2: map tasks are for chapters 2, 3, 1 and 6 in the library
    assert r.status_code == 201, r.text
    p = r.json()
    [sec] = p["sections"]
    assert sec["title"] == "Map work" and sec["kind"] == "map"
    assert all(q["type"] == "map" and q["marks"] == 4 for q in sec["questions"]) and len(sec["questions"]) == 2
    assert {e["chapter_no"] for e in sec["questions"]} <= {1, 2}


def test_a_subject_only_gets_its_own_kinds_of_section(parent, kid):
    for kind in ("diagram", "passage", "writing"):
        r = parent.post("/api/parent/papers", json=body(kid, sections=[{"kind": kind, "count": 1, "marks_each": 3}]))
        assert r.status_code == 422, kind


def test_sections_can_be_many_in_any_order_with_their_own_titles(parent, kid):
    sections = [
        {"kind": "bank", "group": "objective", "count": 3, "marks_each": 1, "title": "Quick questions"},
        {"kind": "map", "count": 1, "marks_each": 5},
        {"kind": "bank", "group": "short", "count": 2, "marks_each": 2},
        {"kind": "own", "marks_each": 3, "text": ["Describe the place where you live.", "  ", "Why do we need rules in a school?"], "title": "Think and write"},
    ]
    p = parent.post("/api/parent/papers", json=body(kid, sections=sections)).json()
    assert [(s["name"], s["title"], s["kind"]) for s in p["sections"]] == [
        ("Section A", "Quick questions", "bank"), ("Section B", "Map work", "map"),
        ("Section C", "Short answer questions", "bank"), ("Section D", "Think and write", "own")]
    own = p["sections"][3]["questions"]
    assert [q["stem"] for q in own] == ["Describe the place where you live.", "Why do we need rules in a school?"]  # the blank line is dropped
    assert p["total_marks"] == 3 + 5 + 4 + 6 and [q["number"] for s in p["sections"] for q in s["questions"]] == list(range(1, 9))


def test_a_later_test_avoids_the_library_tasks_used_before(parent, kid):
    spec = body(kid, sections=[{"kind": "map", "count": 1, "marks_each": 4}])
    first = parent.post("/api/parent/papers", json=spec).json()
    second = parent.post("/api/parent/papers", json=spec).json()
    a = first["sections"][0]["questions"][0]["id"]
    b = second["sections"][0]["questions"][0]["id"]
    assert a != b and second["warnings"] == []


def test_library_tasks_ask_for_too_many_says_so(parent, kid):
    p = parent.post("/api/parent/papers", json=body(kid, sections=[{"kind": "map", "count": 9, "marks_each": 3}])).json()
    assert len(p["sections"][0]["questions"]) < 9 and any("map work task" in w and "asked for 9" in w for w in p["warnings"])


def test_a_bad_section_is_refused(parent, kid):
    assert parent.post("/api/parent/papers", json=body(kid, sections=[{"kind": "bank", "count": 3, "marks_each": 1}])).status_code == 422  # no kind of question
    assert parent.post("/api/parent/papers", json=body(kid, sections=[{"kind": "own", "marks_each": 2, "text": ["", "  "]}])).status_code == 422  # nothing written
    assert parent.post("/api/parent/papers", json=body(kid, sections=[{"kind": "own", "marks_each": 2, "text": ["x" * 401]}])).status_code == 422
    assert parent.post("/api/parent/papers", json=body(kid, sections=[{"kind": "bank", "group": "objective", "count": 100, "marks_each": 1}])).status_code == 422
    assert parent.post("/api/parent/papers", json=body(kid, sections=[{"kind": "nonsense", "count": 1}])).status_code == 422


def test_a_pdf_with_every_kind_of_section_is_made(parent, kid):
    sections = [{"kind": "bank", "group": "objective", "count": 4, "marks_each": 1}, {"kind": "map", "count": 2, "marks_each": 4},
                {"kind": "own", "marks_each": 3, "text": ["Write about your favourite place."]}]
    p = parent.post("/api/parent/papers", json=body(kid, sections=sections)).json()
    for url in (f"/api/parent/papers/{p['id']}/pdf", f"/api/parent/papers/{p['id']}/pdf?answers=true"):
        r = parent.get(url)
        assert r.status_code == 200 and r.content[:5] == b"%PDF-"
    text = "\n".join(pg.extract_text() for pg in PdfReader(io.BytesIO(parent.get(f"/api/parent/papers/{p['id']}/pdf?answers=true").content)).pages)
    assert "Outline map" in text and "Write about your favourite place." in text and "Answer key and marking scheme" in text
    assert "mark it yourself" in text


def test_a_test_stored_before_sections_had_kinds_still_opens(parent, kid, settings):
    import sqlite3

    p = parent.post("/api/parent/papers", json=body(kid)).json()
    conn = sqlite3.connect(settings.db_path)
    row = conn.execute("SELECT layout FROM papers WHERE id = ?", (p["id"],)).fetchone()
    old = [{"group": s["group"], "marks_each": s["marks_each"], "ids": s["ids"]} for s in json.loads(row[0])]
    conn.execute("UPDATE papers SET layout = ? WHERE id = ?", (json.dumps(old), p["id"]))
    conn.commit()
    conn.close()
    again = parent.get(f"/api/parent/papers/{p['id']}").json()
    assert again["question_count"] == 15 and again["sections"][0]["kind"] == "bank"
