"""Lay a paper out as a PDF (A4), with an optional answer key and marking scheme.

Uses fpdf2 with HarfBuzz text shaping, so Hindi and Sanskrit (Devanagari) join up correctly. The text font is a system
font with wide coverage (Arial Unicode on a Mac); set OWLMATE_PDF_FONT to a .ttf or .otf file to use another one.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from fpdf import FPDF

REGULAR_FONTS = [
    "/System/Library/Fonts/Supplemental/Arial Unicode.ttf",
    "/Library/Fonts/Arial Unicode.ttf",
    "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
]
BOLD_FONTS = [
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
    "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
]
MARGIN = 15.0
LINE = 5.6


class NoFont(RuntimeError):
    """No font with enough coverage was found."""


def find_font(candidates: list[str], env: str | None = None) -> str | None:
    if env and os.environ.get(env) and Path(os.environ[env]).is_file():
        return os.environ[env]
    return next((c for c in candidates if Path(c).is_file()), None)


def marks_text(m: float) -> str:
    return f"[{m:g}]"


class PaperPdf(FPDF):
    def __init__(self, footer_text: str) -> None:
        super().__init__(format="A4", unit="mm")
        self.footer_text = footer_text
        self.set_margins(MARGIN, MARGIN, MARGIN)
        self.set_auto_page_break(True, margin=18)
        reg = find_font(REGULAR_FONTS, "OWLMATE_PDF_FONT")
        if reg is None:
            raise NoFont("No font was found for the PDF. Set OWLMATE_PDF_FONT in config.env to a .ttf file (for example Arial Unicode).")
        self.add_font("T", "", reg)
        bold = find_font(BOLD_FONTS)
        self.add_font("T", "B", bold or reg)
        self.set_text_shaping(True)

    def footer(self) -> None:
        self.set_y(-12)
        self.set_font("T", "", 8)
        self.set_text_color(110, 110, 110)
        self.cell(0, 5, self.footer_text, align="L")
        self.set_x(-MARGIN - 30)
        self.cell(30, 5, f"Page {self.page_no()} of {{nb}}", align="R")
        self.set_text_color(0, 0, 0)

    # ---- helpers ----

    @property
    def width(self) -> float:
        return self.w - 2 * MARGIN

    def style(self, bold: bool, text: str) -> str:
        """Bold only when the bold font can show the text: its glyphs are Latin, so other scripts stay regular."""
        return "B" if bold and all(ord(c) < 0x250 or c in "—–·•’‘“”" for c in text) else ""

    def room(self, need: float) -> None:
        """Start a new page if `need` mm would not fit."""
        if self.get_y() + need > self.h - 18:
            self.add_page()

    def para(self, text: str, size: float = 10.5, bold: bool = False, indent: float = 0, width: float | None = None, gap: float = 1.2) -> None:
        self.set_font("T", self.style(bold, text), size)
        self.set_x(MARGIN + indent)
        self.multi_cell((width or self.width) - indent, LINE * size / 10.5, text, new_x="LMARGIN", new_y="NEXT")
        self.ln(gap)

    def ruled_lines(self, n: int) -> None:
        self.set_draw_color(170, 170, 170)
        for _ in range(n):
            self.room(8)
            y = self.get_y() + 7
            self.line(MARGIN + 6, y, self.w - MARGIN, y)
            self.set_y(y)
        self.set_draw_color(0, 0, 0)
        self.ln(3)


def stem_row(pdf: PaperPdf, label: str, stem: str, marks: float, indent: float = 0, bold_label: bool = True) -> None:
    """A numbered line of text with its marks at the right edge."""
    stem_w = pdf.width - 24 - indent
    y0 = pdf.get_y()
    pdf.set_font("T", "B" if bold_label else "", 10.5)
    pdf.set_x(MARGIN + indent)
    pdf.cell(9, LINE, label)
    pdf.set_font("T", "", 10.5)
    pdf.set_xy(MARGIN + indent + 9, y0)
    pdf.multi_cell(stem_w, LINE, stem, new_x="LMARGIN", new_y="NEXT")
    y1 = pdf.get_y()
    pdf.set_xy(pdf.w - MARGIN - 15, y0)
    pdf.set_font("T", "", 10)
    pdf.cell(15, LINE, marks_text(marks), align="R")
    pdf.set_y(y1 + 0.5)


def blank_box(pdf: PaperPdf, height: float, caption: str) -> None:
    pdf.room(height + 6)
    x, y = MARGIN + 9, pdf.get_y() + 1
    pdf.set_draw_color(150, 150, 150)
    pdf.rect(x, y, pdf.width - 9, height)
    pdf.set_font("T", "", 8)
    pdf.set_text_color(150, 150, 150)
    pdf.set_xy(x, y + height - 5)
    pdf.cell(pdf.width - 9, 4, caption, align="C")
    pdf.set_text_color(0, 0, 0)
    pdf.set_draw_color(0, 0, 0)
    pdf.set_y(y + height + 4)


def special_block(pdf: PaperPdf, q: dict[str, Any]) -> bool:
    """Passages, writing tasks, map work, diagrams and the parent's own questions. False for a bank question."""
    kind = q["type"]
    if kind not in ("passage", "writing", "map", "diagram", "own"):
        return False
    pdf.room(30)
    if kind == "passage":
        stem_row(pdf, f"{q['number']}.", q["stem"], q["marks"])
        pdf.set_x(MARGIN + 9)
        pdf.set_fill_color(247, 247, 250)
        pdf.set_draw_color(190, 190, 200)
        if q.get("passage_title"):
            pdf.set_font("T", pdf.style(True, q["passage_title"]), 10)
            pdf.multi_cell(pdf.width - 9, LINE, q["passage_title"], border="LTR", fill=True, new_x="LMARGIN", new_y="NEXT")
            pdf.set_x(MARGIN + 9)
        pdf.set_font("T", "", 10.5)
        pdf.multi_cell(pdf.width - 9, LINE + 0.4, q["passage"], border="LBR" if q.get("passage_title") else 1, fill=True, new_x="LMARGIN", new_y="NEXT")
        pdf.set_draw_color(0, 0, 0)
        pdf.ln(2)
        for part in q["parts"]:
            pdf.room(18)
            stem_row(pdf, part["label"], part["stem"], part["marks"], indent=6, bold_label=False)
            if part["options"]:
                for o in part["options"]:
                    pdf.set_x(MARGIN + 21)
                    pdf.multi_cell(pdf.width - 21, LINE, f"({o['key']})  {o['text']}", new_x="LMARGIN", new_y="NEXT")
                pdf.ln(1.5)
            else:
                pdf.ruled_lines(max(1, min(int(part["marks"] * 2), 3)))
        pdf.ln(2)
        return True
    stem_row(pdf, f"{q['number']}.", q["stem"], q["marks"])
    if kind in ("writing", "own"):
        pdf.ruled_lines(q.get("lines", 8))
    elif kind == "map":
        blank_box(pdf, q.get("box", 70), "Outline map")
    else:
        blank_box(pdf, q.get("box", 60), "Draw here")
    return True


def question_block(pdf: PaperPdf, q: dict[str, Any], true_false: tuple[str, str] = ("True", "False")) -> None:
    if special_block(pdf, q):
        return
    label = f"{q['number']}."
    stem_w = pdf.width - 24
    est = 6 + LINE * (1 + len(q["stem"]) // 80) + (LINE * len(q["options"]) if q["type"] == "mcq" else LINE)
    pdf.room(min(est, 60))
    y0 = pdf.get_y()
    pdf.set_font("T", "B", 10.5)
    pdf.set_x(MARGIN)
    pdf.cell(9, LINE, label)
    pdf.set_font("T", "", 10.5)
    pdf.set_xy(MARGIN + 9, y0)
    pdf.multi_cell(stem_w, LINE, q["stem"], new_x="LMARGIN", new_y="NEXT")
    y1 = pdf.get_y()
    pdf.set_xy(pdf.w - MARGIN - 15, y0)
    pdf.set_font("T", "", 10)
    pdf.cell(15, LINE, marks_text(q["marks"]), align="R")
    pdf.set_y(y1 + 0.5)
    if q["type"] == "mcq":
        for o in q["options"]:
            pdf.set_x(MARGIN + 12)
            pdf.multi_cell(pdf.width - 12, LINE, f"({o['key']})  {o['text']}", new_x="LMARGIN", new_y="NEXT")
    elif q["type"] == "true_false":
        pdf.set_x(MARGIN + 12)
        pdf.cell(0, LINE, f"(A)  {true_false[0]}        (B)  {true_false[1]}", new_x="LMARGIN", new_y="NEXT")
    elif q["type"] == "long":
        pdf.ruled_lines(max(6, int(q["marks"] * 2)))
        return
    elif q["type"] in ("short", "fill_blank"):
        pdf.ruled_lines(1 if q["type"] == "fill_blank" else max(2, min(int(q["marks"] * 2), 6)))
        return
    pdf.ln(3)


def heading_room(q: dict[str, Any]) -> float:
    """How much space a section heading and its first task need, so the heading is never left alone at the foot of a page."""
    kind = q["type"]
    if kind == "passage":
        return 20 + LINE * (len(q["passage"]) // 85 + 2) + 18
    if kind in ("writing", "own"):
        return 24 + 7.3 * q.get("lines", 8)
    if kind in ("map", "diagram"):
        return 30 + q.get("box", 60)
    return 32


def answer_key(pdf: PaperPdf, paper: dict[str, Any]) -> None:
    pdf.add_page()
    pdf.set_font("T", "B", 14)
    pdf.cell(0, 8, "Answer key and marking scheme", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("T", "", 9)
    pdf.cell(0, 5, f"{paper['title']} · {paper['subject_name']} · Maximum marks {paper['total_marks']:g}", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(3)
    for sec in paper["sections"]:
        pdf.room(14)
        pdf.set_font("T", pdf.style(True, sec["title"]), 11)
        pdf.cell(0, 7, f"{sec['name']}: {sec['title']}", new_x="LMARGIN", new_y="NEXT")
        if sec["group"] == "objective":
            line = "     ".join(f"{q['number']}. {q['answer']}" for q in sec["questions"])
            pdf.para(line, size=10.5, gap=2)
            for q in sec["questions"]:
                if q["explanation"]:
                    pdf.para(f"{q['number']}. {q['explanation']}", size=8.5, indent=4, gap=0.5)
            pdf.ln(2)
        else:
            for q in sec["questions"]:
                pdf.room(18)
                if q["type"] == "passage":
                    pdf.para(f"{q['number']}. Passage questions ({q['marks']:g} marks)", size=10, gap=0.5)
                    for part in q["parts"]:
                        pdf.para(f"{part['label']}  {part['answer']}  [{part['marks']:g}]", size=9.5, indent=6, gap=0.3)
                    pdf.ln(2)
                    continue
                if q["type"] == "own":
                    pdf.para(f"{q['number']}. ({q['marks']:g} marks)  Your own question: mark it yourself.", size=10, gap=2)
                    continue
                pdf.para(f"{q['number']}. ({q['marks']:g} marks)  {q['answer']}", size=10, gap=0.5)
                for p in q["rubric"]:
                    pdf.para(f"•  {p['point']}  [{p['marks']:g}]", size=9, indent=6, gap=0)
                pdf.ln(2)


def render(paper: dict[str, Any], *, include_answers: bool = False) -> bytes:
    pdf = PaperPdf(f"{paper['title']} · made with OwlMate")
    pdf.alias_nb_pages()
    pdf.add_page()
    if paper.get("school"):
        pdf.set_font("T", pdf.style(True, paper["school"]), 15)
        pdf.cell(0, 8, paper["school"], align="C", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("T", pdf.style(True, paper["title"]), 13)
    pdf.cell(0, 7, paper["title"], align="C", new_x="LMARGIN", new_y="NEXT")
    sub = f"Class {paper['grade']} · {paper['subject_name']} · {paper['board_name']}"
    if paper.get("exam_name"):
        sub = f"{paper['exam_name']} · " + sub
    pdf.set_font("T", "", 10)
    pdf.cell(0, 6, sub, align="C", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(2)
    time_text = f"Time: {paper['duration']}" if paper.get("duration") else ""
    pdf.set_font("T", "B", 10.5)
    pdf.cell(pdf.width / 2, 6, time_text)
    pdf.cell(pdf.width / 2, 6, f"Maximum marks: {paper['total_marks']:g}", align="R", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("T", "", 10.5)
    pdf.cell(pdf.width * 0.5, 7, "Name: " + "_" * 28)
    pdf.cell(pdf.width * 0.25, 7, "Roll no.: " + "_" * 6)
    pdf.cell(pdf.width * 0.25, 7, "Date: " + "_" * 8, new_x="LMARGIN", new_y="NEXT")
    pdf.set_draw_color(0, 0, 0)
    pdf.line(MARGIN, pdf.get_y() + 1.5, pdf.w - MARGIN, pdf.get_y() + 1.5)
    pdf.ln(4)
    if paper.get("instructions"):
        pdf.para("General instructions", size=10.5, bold=True, gap=0.5)
        for line in paper["instructions"]:
            pdf.para(f"•  {line}", size=9.5, indent=3, gap=0.3)
        pdf.ln(2)
    for sec in paper["sections"]:
        # keep a heading with its first question: a tall task (a map, a diagram, a passage) moves to the next page whole
        first = sec["questions"][0]
        pdf.room(heading_room(first))
        pdf.set_fill_color(235, 235, 240)
        pdf.set_font("T", pdf.style(True, sec["title"]), 11)
        pdf.cell(pdf.width - 32, 7, f"{sec['name']}: {sec['title']}", fill=True)
        pdf.cell(32, 7, f"{sec['marks']:g} marks", align="R", fill=True, new_x="LMARGIN", new_y="NEXT")
        pdf.ln(2.5)
        for q in sec["questions"]:
            question_block(pdf, q, ("सही", "गलत") if paper.get("subject") in ("hindi", "sanskrit") else ("True", "False"))
    pdf.set_font("T", "", 9)
    pdf.room(12)
    pdf.cell(0, 6, "— End of paper —", align="C", new_x="LMARGIN", new_y="NEXT")
    if include_answers:
        answer_key(pdf, paper)
    return bytes(pdf.output())
