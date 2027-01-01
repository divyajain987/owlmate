"""Exam-style layouts: the 25-mark cyclic test and the 80-mark term exam, for every subject."""

import pytest

from owlmate_local import paper_layouts as pl, papers
from owlmate_local.qbank import SUBJECT_NAMES

from .test_paper_generator import body, data_dir, kid  # noqa: F401  (fixtures)


@pytest.mark.parametrize("subject", sorted(SUBJECT_NAMES))
def test_every_subject_has_a_cyclic_test_and_a_term_exam_that_add_up(subject):
    layouts = {l["kind"]: l for l in pl.layouts_for(subject)}
    assert set(layouts) == {"cyclic", "term"}
    for kind, l in layouts.items():
        assert l["marks"] == l["total_marks"] == pl.KINDS[kind]["total"], (subject, kind, l["marks"])
        assert sum(s["count"] for s in l["sections"]) <= papers.MAX_QUESTIONS
        assert l["id"] == f"{subject}-{kind}" and pl.layout(l["id"])["name"] == l["name"]
        assert sum(l["mix"].values()) == 100


def test_the_layouts_endpoint_lists_them(parent, client):
    got = parent.get("/api/parent/papers/layouts?subject=science").json()
    assert [g["kind"] for g in got] == ["cyclic", "term"] and got[0]["total_marks"] == 25 and got[1]["total_marks"] == 80
    assert parent.get("/api/parent/papers/layouts?subject=nope").status_code == 404
    assert client.get("/api/parent/papers/layouts?subject=science").status_code in (401, 403)


def test_a_themed_section_takes_its_themes_first_and_says_when_it_ran_short(kid, parent):
    # the test bank has one sub-topic, "Topic": asking for another theme finds none and the section is filled from the rest
    sec = {"group": "objective", "count": 4, "marks_each": 1, "themes": ["Grammar"], "title": "Grammar"}
    r = parent.post("/api/parent/papers", json=body(kid, sections=[sec], layout_id="social-science-cyclic", target_marks=4))
    assert r.status_code == 201, r.text
    paper = r.json()
    assert len(paper["sections"][0]["questions"]) == 4
    assert any("of the kind" in w for w in paper["warnings"])
    sec["themes"] = ["Topic"]
    ok = parent.post("/api/parent/papers", json=body(kid, sections=[sec])).json()
    assert not any("of the kind" in w for w in ok["warnings"])


# ---- a past paper kept in the content library as a layout ---------------------------------------

from .test_papers import ask, approve, upload  # noqa: E402
from .test_paper_generator import body as paper_body  # noqa: E402


def cyclic_text() -> bytes:
    lines = ["AMNS International School", "Cyclic Test 2025   Maximum Marks: 25", "Section A (1 mark each)"]
    for n in range(1, 10):
        lines += [f"{n}. Which is the right answer to question {n}?", "(A) one", "(B) two", "(C) three", "(D) four"]
    lines.append("Section B (2 marks each)")
    lines += [f"{n}. Explain idea number {n} in two lines. [2 marks]" for n in range(10, 14)]
    lines.append("Section C")
    lines += [f"{n}. Write a short note on topic {n}. [4 marks]" for n in range(14, 16)]
    return "\n".join(lines).encode()


def test_a_kept_paper_becomes_a_layout_and_a_made_paper_says_how_alike_it_is(parent, client, admin, kid):
    ask(parent); approve(admin)
    up = upload(parent, cyclic_text(), "cyclic.txt", subject="social-science", exam_name="Cyclic Test 2025", total_marks="25", make_layout="yes")
    assert up.status_code == 201, up.text
    row = up.json()
    assert row["make_layout"] is True and row["layout"]["total_marks"] == 25
    assert [s["group"] for s in row["layout"]["sections"]] == ["objective", "short", "long"]

    mine = [l for l in parent.get("/api/parent/papers/layouts?subject=social-science").json() if l["id"].startswith("src-")]
    assert len(mine) == 1 and mine[0]["name"] == "Cyclic Test 2025 (your paper)" and mine[0]["kind"] == "cyclic" and mine[0]["marks"] == 25
    # the flag is only a choice: a paper not flagged gives no layout
    plain = upload(parent, cyclic_text().replace(b"2025", b"2024"), "other.txt", subject="social-science").json()
    assert plain["make_layout"] is False and plain["layout"] is None
    assert len([l for l in parent.get("/api/parent/papers/layouts?subject=social-science").json() if l["id"].startswith("src-")]) == 1

    lay = mine[0]
    secs = [{"group": s["group"], "count": s["count"], "marks_each": s["marks_each"]} for s in lay["sections"]]
    p = parent.post("/api/parent/papers", json=paper_body(kid, sections=secs, layout_id=lay["id"], target_marks=lay["total_marks"])).json()
    assert p["layout"]["id"] == lay["id"] and 0 <= p["layout"]["similarity"] <= 100
    assert p["layout"]["similarity"] >= 80  # the same split of marks


def test_similarity_is_100_for_the_same_split_and_falls_when_it_differs():
    sections = [{"kind": "bank", "group": "objective", "marks": 10}, {"kind": "bank", "group": "short", "marks": 15}]
    assert pl.similarity(sections, [("objective", 10), ("short", 15)]) == 100
    assert pl.similarity(sections, [("objective", 25)]) == 40
    assert pl.similarity(sections, [("long", 25)]) == 0


def test_hindi_grammar_and_lesson_sections_are_written_and_the_passages_are_long():
    from owlmate_local import paper_library as lib
    for l in pl.layouts_for("hindi"):
        for s in l["sections"]:
            if s["kind"] == "bank":
                assert s["group"] == "short" and s["chapters"], s["title"]  # no multiple choice, and only from the grammar or lesson chapters
    new = lib.candidates("passage", "hindi", set())
    assert len(new) >= 6 and all(len(p["text"].split()) >= 190 for p in new)
    assert all(not part["options"] and part["marks"] > 0 for p in new for part in p["parts"])
    assert all(sum(part["marks"] for part in p["parts"]) == pl.PASSAGE_MARKS["hindi"] for p in new)
    assert lib.get("lib:hindi:passage:1") is not None  # a test made before still rebuilds


def test_no_multiple_choice_in_language_and_social_science_papers_and_a_few_in_maths_and_science():
    from owlmate_local import paper_library as lib
    for subject in pl.NO_CHOICE_SUBJECTS:
        for l in pl.layouts_for(subject):
            assert all(s.get("group") != "objective" for s in l["sections"]), (subject, l["kind"])
    for subject in ("english", "hindi", "sanskrit"):
        assert all(not part["options"] for p in lib.PASSAGES if p["id"].split(":")[1] == subject for part in p["parts"]), subject
    for subject in ("maths", "science"):
        mcq = {l["kind"]: sum(s["count"] for s in l["sections"] if s.get("group") == "objective") for l in pl.layouts_for(subject)}
        assert mcq == {"cyclic": 3, "term": 10}, (subject, mcq)
