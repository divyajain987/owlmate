"""What a parent agrees to before they can add to the content library, and the record of who did.

The wording is versioned. A parent's answer is saved together with the exact text they saw, so the app
owner can see later what was agreed. If the wording changes, the version changes, and a parent who
agreed to the old wording is asked again before they can share anything more.
"""

from __future__ import annotations

VERSION = "2026-12-27.1"

TITLE = "Add to OwlMate's content library"

PARAGRAPHS = [
    "You can add learning material to OwlMate's content library: previous-year papers, worksheets, books "
    "as PDFs, notes and similar, as files or as photos taken with a camera. The app owner reads what you add.",
    "OwlMate may use what you add to add new practice questions to its question bank (the app owner checks "
    "every question before a child sees it), and to learn how questions are worded, how hard they are and how "
    "they are marked, so it can make more questions and sample papers in the same style. Questions made this "
    "way are new questions, not copies of the paper.",
    "Your original files stay on the computer that runs OwlMate and are seen only by the app owner. When the "
    "app owner chooses to add a file to the knowledge base, its pages (text and pictures) are sent to an AI "
    "service (Anthropic's Claude) so they can be read. Nothing is sent unless the app owner makes that choice, "
    "and the questions it finds are checked by the app owner before any child sees them.",
    "Adding to the library is optional. You can withdraw your consent at any time, and that stops any new "
    "uploads. Withdrawing does not undo anything: what you have already added, and any questions made from it, "
    "stay in OwlMate's library and question bank, and you can no longer remove them once you have withdrawn.",
]

CHECKS = [
    # (the third box covers sending to the AI service; "may_ai" below)
    {
        "id": "may_share",
        "text": "I am allowed to share these files (they are my own child's, or the school, board or publisher "
                "allows sharing them), and they do not show another child's name or marks.",
    },
    {
        "id": "may_use",
        "text": "I agree that OwlMate may use what I add to improve its question bank and its learning, as "
                "described above.",
    },
    {
        "id": "may_ai",
        "text": "I agree that the pages of what I add may be sent to an AI service (Anthropic's Claude) to be "
                "read, as described above.",
    },
]

STATUSES = ("requested", "approved", "denied", "revoked", "withdrawn")


def view() -> dict:
    return {"version": VERSION, "title": TITLE, "paragraphs": PARAGRAPHS, "checks": CHECKS}


def text() -> str:
    """The wording as one block of plain text, saved with a parent's answer."""
    lines = [TITLE, ""] + PARAGRAPHS + [""] + [f"[x] {c['text']}" for c in CHECKS]
    return "\n".join(lines)
