"""SQLite storage: practice rounds and the answers given in them."""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator

# Each entry moves the database up one version (PRAGMA user_version). Only ever append.
MIGRATIONS = [
    """
    CREATE TABLE rounds (
        id              INTEGER PRIMARY KEY,
        chapter_key     TEXT NOT NULL,
        kind            TEXT NOT NULL CHECK (kind IN ('chapter', 'retry_wrong')),
        parent_round_id INTEGER REFERENCES rounds(id),
        question_ids    TEXT NOT NULL,          -- JSON list, in the order shown
        started_at      TEXT NOT NULL,
        finished_at     TEXT
    );
    CREATE INDEX rounds_chapter ON rounds(chapter_key, started_at);

    CREATE TABLE answers (
        round_id    INTEGER NOT NULL REFERENCES rounds(id),
        question_id TEXT NOT NULL,
        chosen      TEXT NOT NULL,
        is_correct  INTEGER NOT NULL CHECK (is_correct IN (0, 1)),
        answered_at TEXT NOT NULL,
        PRIMARY KEY (round_id, question_id)
    );
    CREATE INDEX answers_question ON answers(question_id, answered_at);
    """,
    # v2: students, sign-in sessions, and an owner for each round.
    # Rounds played before v2 have no student; the first student to register takes them over.
    """
    CREATE TABLE students (
        id            INTEGER PRIMARY KEY,
        first_name    TEXT NOT NULL,
        last_name     TEXT NOT NULL,
        school        TEXT NOT NULL,
        board         TEXT NOT NULL,
        grade         INTEGER NOT NULL CHECK (grade BETWEEN 1 AND 12),
        section       TEXT,
        date_of_birth TEXT,
        parent_email  TEXT,
        pin_hash      TEXT NOT NULL,
        created_at    TEXT NOT NULL
    );

    CREATE TABLE sessions (
        token_hash  TEXT PRIMARY KEY,
        student_id  INTEGER NOT NULL REFERENCES students(id) ON DELETE CASCADE,
        created_at  TEXT NOT NULL
    );

    ALTER TABLE rounds ADD COLUMN student_id INTEGER REFERENCES students(id);
    CREATE INDEX rounds_student ON rounds(student_id, chapter_key);
    """,
    # v3: students log in with email + password, and the email is confirmed by an emailed code.
    # (Needs SQLite 3.35+ for DROP COLUMN.) A student made under v2 has a PIN but no email, so they
    # can never log in: their account is removed and any rounds they played go back to "no owner",
    # which the first student to confirm an email takes over. The app backs up the database first.
    """
    DELETE FROM sessions;
    UPDATE rounds SET student_id = NULL WHERE student_id IS NOT NULL;
    DELETE FROM students;

    ALTER TABLE students ADD COLUMN email TEXT;              -- lower case; the login name
    ALTER TABLE students ADD COLUMN email_verified_at TEXT;  -- NULL until the code is confirmed
    ALTER TABLE students ADD COLUMN password_hash TEXT;
    ALTER TABLE students DROP COLUMN pin_hash;
    CREATE UNIQUE INDEX students_email ON students(email);

    -- A 6-digit code emailed to the student: purpose 'verify' (confirm the email) or 'reset'
    -- (forgot password). Only a salted hash is stored; a code works once, for 15 minutes,
    -- and dies after 5 wrong guesses.
    CREATE TABLE email_codes (
        id          INTEGER PRIMARY KEY,
        student_id  INTEGER NOT NULL REFERENCES students(id) ON DELETE CASCADE,
        purpose     TEXT NOT NULL CHECK (purpose IN ('verify', 'reset')),
        salt        TEXT NOT NULL,
        code_hash   TEXT NOT NULL,
        created_at  TEXT NOT NULL,
        expires_at  TEXT NOT NULL,
        attempts    INTEGER NOT NULL DEFAULT 0,
        used_at     TEXT
    );
    CREATE INDEX email_codes_student ON email_codes(student_id, purpose, created_at);
    """,
    # v4: parents and children. A parent has the email, password and emailed-code login; children are
    # profiles under a parent with their own username + password (set by the parent), so a parent
    # and child can share an email address, or the child can have none. Sessions now carry a role.
    # A student made under v3 becomes a parent account (their email and password) plus a child
    # profile with the same details and no password until the parent sets one. Pending sign-ups
    # (email never confirmed) are dropped, and everyone is logged out.
    """
    DROP TABLE sessions;
    DROP TABLE email_codes;

    CREATE TABLE parents (
        id                INTEGER PRIMARY KEY,
        email             TEXT NOT NULL UNIQUE,       -- lower case; the parent's login name
        email_verified_at TEXT,
        password_hash     TEXT NOT NULL,
        first_name        TEXT NOT NULL,
        last_name         TEXT NOT NULL,
        created_at        TEXT NOT NULL
    );
    INSERT INTO parents (email, email_verified_at, password_hash, first_name, last_name, created_at)
        SELECT email, email_verified_at, password_hash, first_name, last_name, created_at
        FROM students
        WHERE email_verified_at IS NOT NULL AND email IS NOT NULL AND password_hash IS NOT NULL;

    ALTER TABLE students ADD COLUMN parent_id INTEGER REFERENCES parents(id);
    ALTER TABLE students ADD COLUMN username TEXT;   -- lower case; the child's login name
    UPDATE students SET parent_id = (SELECT p.id FROM parents p WHERE p.email = students.email);
    UPDATE students SET password_hash = NULL;        -- the old password now belongs to the parent
    DELETE FROM students WHERE parent_id IS NULL;
    DROP INDEX students_email;
    ALTER TABLE students DROP COLUMN email;
    ALTER TABLE students DROP COLUMN email_verified_at;
    ALTER TABLE students DROP COLUMN parent_email;
    CREATE UNIQUE INDEX students_username ON students(username);
    CREATE INDEX students_parent ON students(parent_id);

    CREATE TABLE sessions (
        token_hash  TEXT PRIMARY KEY,
        role        TEXT NOT NULL CHECK (role IN ('parent', 'child')),
        parent_id   INTEGER REFERENCES parents(id) ON DELETE CASCADE,
        student_id  INTEGER REFERENCES students(id) ON DELETE CASCADE,
        created_at  TEXT NOT NULL,
        last_seen   TEXT NOT NULL,
        CHECK ((role = 'parent' AND parent_id IS NOT NULL AND student_id IS NULL)
            OR (role = 'child' AND student_id IS NOT NULL AND parent_id IS NULL))
    );

    CREATE TABLE email_codes (
        id          INTEGER PRIMARY KEY,
        parent_id   INTEGER NOT NULL REFERENCES parents(id) ON DELETE CASCADE,
        purpose     TEXT NOT NULL CHECK (purpose IN ('verify', 'reset')),
        salt        TEXT NOT NULL,
        code_hash   TEXT NOT NULL,
        created_at  TEXT NOT NULL,
        expires_at  TEXT NOT NULL,
        attempts    INTEGER NOT NULL DEFAULT 0,
        used_at     TEXT
    );
    CREATE INDEX email_codes_parent ON email_codes(parent_id, purpose, created_at);
    """,
    # v5: a parent can change their login email. The new address is held in pending_email until a
    # code sent to it is typed. Emailed codes get a third purpose, so that table is rebuilt (codes are
    # short-lived, so any unused ones are simply dropped).
    """
    DROP TABLE email_codes;
    CREATE TABLE email_codes (
        id          INTEGER PRIMARY KEY,
        parent_id   INTEGER NOT NULL REFERENCES parents(id) ON DELETE CASCADE,
        purpose     TEXT NOT NULL CHECK (purpose IN ('verify', 'reset', 'change_email')),
        salt        TEXT NOT NULL,
        code_hash   TEXT NOT NULL,
        created_at  TEXT NOT NULL,
        expires_at  TEXT NOT NULL,
        attempts    INTEGER NOT NULL DEFAULT 0,
        used_at     TEXT
    );
    CREATE INDEX email_codes_parent ON email_codes(parent_id, purpose, created_at);
    ALTER TABLE parents ADD COLUMN pending_email TEXT;
    """,
    # v6: a parent's decision on each drafted question. It is tied to a fingerprint of the question,
    # so an approval stops counting if the question is edited afterwards.
    """
    CREATE TABLE question_reviews (
        question_id  TEXT PRIMARY KEY,
        status       TEXT NOT NULL CHECK (status IN ('approved', 'rejected')),
        content_hash TEXT NOT NULL,
        parent_id    INTEGER REFERENCES parents(id) ON DELETE SET NULL,
        decided_at   TEXT NOT NULL
    );
    """,
    # v7: the app owner ("admin"), kept apart from parents and children. The owner reviews drafted
    # questions and manages the content library (uploaded books, papers and saved links). Owner
    # accounts are created at the terminal on this Mac, never through the website. Sessions gain
    # a third role, so that table is rebuilt (everyone is logged out once).
    """
    CREATE TABLE admins (
        id            INTEGER PRIMARY KEY,
        email         TEXT NOT NULL UNIQUE,
        name          TEXT NOT NULL,
        password_hash TEXT NOT NULL,
        created_at    TEXT NOT NULL
    );

    DROP TABLE sessions;
    CREATE TABLE sessions (
        token_hash  TEXT PRIMARY KEY,
        role        TEXT NOT NULL CHECK (role IN ('parent', 'child', 'admin')),
        parent_id   INTEGER REFERENCES parents(id) ON DELETE CASCADE,
        student_id  INTEGER REFERENCES students(id) ON DELETE CASCADE,
        admin_id    INTEGER REFERENCES admins(id) ON DELETE CASCADE,
        created_at  TEXT NOT NULL,
        last_seen   TEXT NOT NULL,
        CHECK (
            (role = 'parent' AND parent_id IS NOT NULL AND student_id IS NULL AND admin_id IS NULL)
         OR (role = 'child'  AND student_id IS NOT NULL AND parent_id IS NULL AND admin_id IS NULL)
         OR (role = 'admin'  AND admin_id IS NOT NULL AND parent_id IS NULL AND student_id IS NULL)
        )
    );

    ALTER TABLE question_reviews ADD COLUMN admin_id INTEGER REFERENCES admins(id) ON DELETE SET NULL;

    -- Books, question papers, worksheets, notes and links the owner adds to improve the content.
    -- Uploaded files live in desktop/var/library (not in git: textbooks are copyrighted).
    CREATE TABLE content_sources (
        id          INTEGER PRIMARY KEY,
        kind        TEXT NOT NULL CHECK (kind IN ('textbook', 'question_paper', 'worksheet', 'notes', 'link')),
        title       TEXT NOT NULL,
        grade       INTEGER CHECK (grade IS NULL OR grade BETWEEN 1 AND 12),
        subject     TEXT,
        chapter_no  INTEGER,
        file_name   TEXT,            -- the name it was uploaded with (cleaned)
        stored_as   TEXT,            -- where it is kept inside the library folder
        mime        TEXT,
        bytes       INTEGER,
        sha256      TEXT,
        url         TEXT,
        pages       INTEGER,
        text_chars  INTEGER,
        status      TEXT NOT NULL CHECK (status IN ('text_ready', 'needs_ocr', 'unreadable', 'link_saved')),
        notes       TEXT,
        admin_id    INTEGER REFERENCES admins(id) ON DELETE SET NULL,
        created_at  TEXT NOT NULL
    );
    CREATE UNIQUE INDEX content_sources_sha ON content_sources(sha256) WHERE sha256 IS NOT NULL;
    CREATE INDEX content_sources_subject ON content_sources(subject, grade, chapter_no);
    """,
    # v8: how an approval was made. "reviewed" = the owner looked at that question and approved it;
    # "bulk" = approved along with others without being read one by one ("mark all as reviewed").
    # Earlier approvals were all made one at a time, so they count as reviewed.
    """
    ALTER TABLE question_reviews ADD COLUMN method TEXT NOT NULL DEFAULT 'reviewed'
        CHECK (method IN ('reviewed', 'bulk'));
    """,
    # v9: practice rounds over several chapters (kind 'custom'), and what a student says about a question.
    # The rounds table is rebuilt because SQLite can't change a CHECK in place. The whole step runs in
    # one transaction, so a failure leaves the database as it was.
    # scope (custom rounds only) is JSON: {"subject", "chapters": [keys], "difficulty", "label"}.
    # question_marks are the student's own emoji marks. question_feedback is what the owner reads:
    # an "incorrect" report with the student's words, or an "out of syllabus" note. content_hash says
    # which version of the question was reported, so a later edit doesn't hide that it was reported.
    """
    BEGIN;
    CREATE TABLE rounds_v9 (
        id              INTEGER PRIMARY KEY,
        chapter_key     TEXT NOT NULL,
        kind            TEXT NOT NULL CHECK (kind IN ('chapter', 'retry_wrong', 'custom')),
        parent_round_id INTEGER REFERENCES rounds(id),
        question_ids    TEXT NOT NULL,
        started_at      TEXT NOT NULL,
        finished_at     TEXT,
        student_id      INTEGER REFERENCES students(id),
        scope           TEXT
    );
    INSERT INTO rounds_v9 (id, chapter_key, kind, parent_round_id, question_ids, started_at, finished_at, student_id)
        SELECT id, chapter_key, kind, parent_round_id, question_ids, started_at, finished_at, student_id
        FROM rounds;
    DROP TABLE rounds;
    ALTER TABLE rounds_v9 RENAME TO rounds;
    CREATE INDEX rounds_chapter ON rounds(chapter_key, started_at);
    CREATE INDEX rounds_student ON rounds(student_id, chapter_key);

    CREATE TABLE question_marks (
        student_id  INTEGER NOT NULL REFERENCES students(id) ON DELETE CASCADE,
        question_id TEXT NOT NULL,
        mark        TEXT NOT NULL CHECK (mark IN
                        ('important', 'revisit', 'favourite', 'dont_know', 'out_of_syllabus', 'incorrect')),
        created_at  TEXT NOT NULL,
        PRIMARY KEY (student_id, question_id, mark)
    );
    CREATE INDEX question_marks_question ON question_marks(question_id, mark);

    CREATE TABLE question_feedback (
        id           INTEGER PRIMARY KEY,
        student_id   INTEGER NOT NULL REFERENCES students(id) ON DELETE CASCADE,
        question_id  TEXT NOT NULL,
        content_hash TEXT NOT NULL,
        kind         TEXT NOT NULL CHECK (kind IN ('incorrect', 'out_of_syllabus')),
        text         TEXT NOT NULL,
        created_at   TEXT NOT NULL,
        status       TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'resolved')),
        resolved_at  TEXT,
        resolved_by  INTEGER REFERENCES admins(id) ON DELETE SET NULL,
        owner_note   TEXT
    );
    CREATE INDEX question_feedback_status ON question_feedback(status, created_at);
    CREATE INDEX question_feedback_question ON question_feedback(question_id);
    COMMIT;
    """,
    # v10: the academic calendar (part of the Study plan), reminders and alerts.
    # calendar_events: a parent's exams, holidays and other dates. student_id NULL = every child of that
    #   parent. For an exam, chapter_keys (JSON) are the chapters it covers; they drive "prepared enough?".
    # alerts: what a parent or child sees when they log in. One per event, child, recipient, kind and day.
    # event_mutes: a parent's snooze or turn-off of one event's reminders, until the event is over.
    # reminder_log: which emails and WhatsApp messages went out, so none is sent twice.
    # parents.phone: optional, for WhatsApp only (E.164, like +919876543210).
    """
    ALTER TABLE parents ADD COLUMN phone TEXT;
    ALTER TABLE parents ADD COLUMN notify_email INTEGER NOT NULL DEFAULT 1 CHECK (notify_email IN (0, 1));
    ALTER TABLE parents ADD COLUMN notify_whatsapp INTEGER NOT NULL DEFAULT 0 CHECK (notify_whatsapp IN (0, 1));

    CREATE TABLE calendar_events (
        id          INTEGER PRIMARY KEY,
        parent_id   INTEGER NOT NULL REFERENCES parents(id) ON DELETE CASCADE,
        student_id  INTEGER REFERENCES students(id) ON DELETE CASCADE,
        kind        TEXT NOT NULL CHECK (kind IN ('exam', 'holiday', 'event')),
        title       TEXT NOT NULL,
        start_date  TEXT NOT NULL,
        end_date    TEXT NOT NULL,
        subject     TEXT,
        chapter_keys TEXT,
        notes       TEXT,
        created_at  TEXT NOT NULL,
        updated_at  TEXT NOT NULL
    );
    CREATE INDEX calendar_events_parent ON calendar_events(parent_id, start_date);
    CREATE INDEX calendar_events_student ON calendar_events(student_id, start_date);

    CREATE TABLE alerts (
        id         INTEGER PRIMARY KEY,
        event_id   INTEGER NOT NULL REFERENCES calendar_events(id) ON DELETE CASCADE,
        student_id INTEGER NOT NULL REFERENCES students(id) ON DELETE CASCADE,
        recipient  TEXT NOT NULL CHECK (recipient IN ('parent', 'child')),
        kind       TEXT NOT NULL CHECK (kind IN ('exam_soon', 'low_preparation', 'no_practice')),
        day        TEXT NOT NULL,
        title      TEXT NOT NULL,
        body       TEXT NOT NULL,
        created_at TEXT NOT NULL,
        read_at    TEXT,
        UNIQUE (event_id, student_id, recipient, kind, day)
    );
    CREATE INDEX alerts_inbox ON alerts(recipient, student_id, read_at);

    CREATE TABLE event_mutes (
        event_id      INTEGER PRIMARY KEY REFERENCES calendar_events(id) ON DELETE CASCADE,
        snoozed_until TEXT,
        disabled      INTEGER NOT NULL DEFAULT 0 CHECK (disabled IN (0, 1)),
        updated_at    TEXT NOT NULL
    );

    CREATE TABLE reminder_log (
        alert_id INTEGER NOT NULL REFERENCES alerts(id) ON DELETE CASCADE,
        channel  TEXT NOT NULL CHECK (channel IN ('email', 'whatsapp')),
        sent_at  TEXT NOT NULL,
        PRIMARY KEY (alert_id, channel)
    );
    """,
    # v11: an exam's syllabus. The text a parent pasted or uploaded is kept as written; the chapters it
    # matched are the event's chapter_keys, and the lines that matched nothing are kept to show the parent.
    """
    ALTER TABLE calendar_events ADD COLUMN syllabus_text TEXT;
    ALTER TABLE calendar_events ADD COLUMN syllabus_unmatched TEXT;  -- JSON list of lines
    """,
    # v12: parents adding to the content library (papers, worksheets, books).
    # library_access: a parent's consent (the exact wording they saw, and which version) and the app owner's
    #   decision. One row per parent. library_access_log keeps every step, so nothing is lost when a row changes.
    # content_sources gets who shared it, and the details of a past paper or worksheet.
    """
    CREATE TABLE library_access (
        parent_id       INTEGER PRIMARY KEY REFERENCES parents(id) ON DELETE CASCADE,
        status          TEXT NOT NULL CHECK (status IN ('requested', 'approved', 'denied', 'revoked', 'withdrawn')),
        consent_version TEXT NOT NULL,
        consent_text    TEXT NOT NULL,
        consented_at    TEXT NOT NULL,
        requested_at    TEXT NOT NULL,
        decided_at      TEXT,
        decided_by      INTEGER REFERENCES admins(id) ON DELETE SET NULL,
        owner_note      TEXT,
        updated_at      TEXT NOT NULL
    );
    CREATE TABLE library_access_log (
        id              INTEGER PRIMARY KEY,
        parent_id       INTEGER NOT NULL REFERENCES parents(id) ON DELETE CASCADE,
        event           TEXT NOT NULL CHECK (event IN
                            ('consented', 'reconsented', 'approved', 'denied', 'revoked', 'withdrawn')),
        consent_version TEXT,
        by_admin        INTEGER REFERENCES admins(id) ON DELETE SET NULL,
        note            TEXT,
        at              TEXT NOT NULL
    );
    CREATE INDEX library_access_log_parent ON library_access_log(parent_id, id);

    ALTER TABLE content_sources ADD COLUMN parent_id INTEGER REFERENCES parents(id) ON DELETE SET NULL;
    ALTER TABLE content_sources ADD COLUMN consent_version TEXT;
    ALTER TABLE content_sources ADD COLUMN exam_year INTEGER;
    ALTER TABLE content_sources ADD COLUMN exam_name TEXT;
    ALTER TABLE content_sources ADD COLUMN school TEXT;
    ALTER TABLE content_sources ADD COLUMN total_marks INTEGER;
    ALTER TABLE content_sources ADD COLUMN has_answer_key INTEGER CHECK (has_answer_key IN (0, 1));
    ALTER TABLE content_sources ADD COLUMN via TEXT NOT NULL DEFAULT 'upload' CHECK (via IN ('upload', 'camera'));
    ALTER TABLE content_sources ADD COLUMN capture_batch TEXT;
    ALTER TABLE content_sources ADD COLUMN page_no INTEGER;
    CREATE INDEX content_sources_parent ON content_sources(parent_id);
    """,
    # v13: what happens to a student's report about a question.
    # question_feedback.context: a snapshot (JSON) of who reported, which question, what practice they had chosen
    #   and any exam syllabus it falls in, taken when they reported. decision/action: the owner's answer.
    # question_withheld: a question taken out of practice because the owner accepted a report. It is tied to the
    #   question's exact text (content_hash), so editing the question puts it back.
    # notices: messages for the owner (a new report) and for a student (their report was sent, or decided).
    """
    ALTER TABLE question_feedback ADD COLUMN context TEXT;
    ALTER TABLE question_feedback ADD COLUMN decision TEXT CHECK (decision IN ('accepted', 'rejected'));
    ALTER TABLE question_feedback ADD COLUMN action TEXT;

    CREATE TABLE question_withheld (
        question_id  TEXT PRIMARY KEY,
        content_hash TEXT NOT NULL,
        reason       TEXT NOT NULL CHECK (reason IN ('incorrect', 'out_of_syllabus')),
        report_id    INTEGER REFERENCES question_feedback(id) ON DELETE SET NULL,
        admin_id     INTEGER REFERENCES admins(id) ON DELETE SET NULL,
        created_at   TEXT NOT NULL
    );

    CREATE TABLE notices (
        id         INTEGER PRIMARY KEY,
        recipient  TEXT NOT NULL CHECK (recipient IN ('admin', 'child')),
        student_id INTEGER REFERENCES students(id) ON DELETE CASCADE,
        kind       TEXT NOT NULL CHECK (kind IN ('report_received', 'report_sent', 'report_decided')),
        report_id  INTEGER REFERENCES question_feedback(id) ON DELETE CASCADE,
        title      TEXT NOT NULL,
        body       TEXT NOT NULL,
        created_at TEXT NOT NULL,
        read_at    TEXT,
        emailed_at TEXT
    );
    CREATE INDEX notices_inbox ON notices(recipient, student_id, read_at);
    """,
    # v14: reading uploaded material into the knowledge base. A job is one press of "Add to knowledge
    # base" (it may cover several pages of one paper); its candidates are the questions found, waiting for
    # the owner. The model, prompt version and token counts are kept so results can be measured.
    """
    CREATE TABLE ingest_jobs (
        id             INTEGER PRIMARY KEY,
        source_id      INTEGER NOT NULL REFERENCES content_sources(id) ON DELETE CASCADE,
        source_ids     TEXT NOT NULL,
        admin_id       INTEGER REFERENCES admins(id),
        mode           TEXT NOT NULL CHECK (mode IN ('extract', 'material')),
        status         TEXT NOT NULL CHECK (status IN ('queued', 'running', 'done', 'failed')),
        step           TEXT,
        grade          INTEGER,
        subject        TEXT,
        page_from      INTEGER,
        page_to        INTEGER,
        pages_sent     INTEGER,
        model          TEXT,
        prompt_version TEXT,
        input_tokens   INTEGER,
        output_tokens  INTEGER,
        found          INTEGER NOT NULL DEFAULT 0,
        profile        TEXT,
        error          TEXT,
        created_at     TEXT NOT NULL,
        started_at     TEXT,
        finished_at    TEXT
    );
    CREATE INDEX ingest_jobs_source ON ingest_jobs(source_id);
    CREATE TABLE kb_candidates (
        id                INTEGER PRIMARY KEY,
        job_id            INTEGER NOT NULL REFERENCES ingest_jobs(id) ON DELETE CASCADE,
        source_id         INTEGER NOT NULL REFERENCES content_sources(id) ON DELETE CASCADE,
        status            TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'approved', 'rejected')),
        number            TEXT,
        page              INTEGER,
        qtype             TEXT NOT NULL,
        stem              TEXT NOT NULL,
        options           TEXT,
        answer            TEXT,
        rubric            TEXT,
        answer_from_paper INTEGER NOT NULL DEFAULT 0,
        explanation       TEXT,
        marks             REAL,
        difficulty        TEXT,
        difficulty_reason TEXT,
        bloom_level       TEXT,
        chapter_no        INTEGER,
        sub_topic         TEXT,
        needs_figure      INTEGER NOT NULL DEFAULT 0,
        confidence        REAL,
        edited            INTEGER NOT NULL DEFAULT 0,
        question_id       TEXT,
        decided_at        TEXT,
        decided_by        INTEGER REFERENCES admins(id)
    );
    CREATE INDEX kb_candidates_job ON kb_candidates(job_id, status);
    """,
    # v15: written answers. The student writes an answer, sees the model answer and marking points, and
    # marks themself; the mark is also recorded as a right or wrong answer so progress keeps working.
    # The board an upload was meant for is kept with the reading job.
    """
    CREATE TABLE written_answers (
        round_id     INTEGER NOT NULL REFERENCES rounds(id),
        question_id  TEXT NOT NULL,
        answer_text  TEXT NOT NULL,
        max_marks    REAL NOT NULL,
        awarded      REAL,
        submitted_at TEXT NOT NULL,
        marked_at    TEXT,
        PRIMARY KEY (round_id, question_id)
    );
    ALTER TABLE ingest_jobs ADD COLUMN board TEXT;
    """,
    # v16: rewards. Stars are a ledger of events (a test earns them, a spent treat is a negative one); badges are earned once;
    # a parent sets treats (for one child or all of theirs) and a child asks for one, the parent gives it.
    """
    CREATE TABLE reward_events (
        id         INTEGER PRIMARY KEY,
        student_id INTEGER NOT NULL REFERENCES students(id) ON DELETE CASCADE,
        kind       TEXT NOT NULL CHECK (kind IN ('practice', 'test', 'spent', 'streak', 'badge', 'report')),
        points     INTEGER NOT NULL,
        ref        TEXT NOT NULL DEFAULT '',
        day        TEXT NOT NULL,
        created_at TEXT NOT NULL
    );
    CREATE INDEX reward_events_student ON reward_events(student_id, day);
    CREATE TABLE reward_badges (
        student_id INTEGER NOT NULL REFERENCES students(id) ON DELETE CASCADE,
        badge_id   TEXT NOT NULL,
        earned_at  TEXT NOT NULL,
        PRIMARY KEY (student_id, badge_id)
    );
    CREATE TABLE reward_items (
        id         INTEGER PRIMARY KEY,
        parent_id  INTEGER NOT NULL REFERENCES parents(id) ON DELETE CASCADE,
        student_id INTEGER REFERENCES students(id) ON DELETE CASCADE,
        title      TEXT NOT NULL,
        cost       INTEGER NOT NULL CHECK (cost >= 1),
        active     INTEGER NOT NULL DEFAULT 1,
        created_at TEXT NOT NULL
    );
    CREATE TABLE reward_claims (
        id         INTEGER PRIMARY KEY,
        student_id INTEGER NOT NULL REFERENCES students(id) ON DELETE CASCADE,
        item_id    INTEGER REFERENCES reward_items(id) ON DELETE SET NULL,
        title      TEXT NOT NULL,
        cost       INTEGER NOT NULL,
        status     TEXT NOT NULL CHECK (status IN ('requested', 'given', 'declined', 'cancelled')),
        note       TEXT,
        created_at TEXT NOT NULL,
        decided_at TEXT
    );
    CREATE INDEX reward_claims_student ON reward_claims(student_id, status);
    """,
    # v17: notices for parents (a child asked for a treat). The table is rebuilt to allow the new recipient and kind.
    """
    ALTER TABLE notices RENAME TO notices_old;
    DROP INDEX notices_inbox;
    CREATE TABLE notices (
        id         INTEGER PRIMARY KEY,
        recipient  TEXT NOT NULL CHECK (recipient IN ('admin', 'child', 'parent')),
        student_id INTEGER REFERENCES students(id) ON DELETE CASCADE,
        parent_id  INTEGER REFERENCES parents(id) ON DELETE CASCADE,
        kind       TEXT NOT NULL CHECK (kind IN ('report_received', 'report_sent', 'report_decided', 'treat_asked')),
        report_id  INTEGER REFERENCES question_feedback(id) ON DELETE CASCADE,
        claim_id   INTEGER,
        title      TEXT NOT NULL,
        body       TEXT NOT NULL,
        created_at TEXT NOT NULL,
        read_at    TEXT,
        emailed_at TEXT
    );
    INSERT INTO notices (id, recipient, student_id, kind, report_id, title, body, created_at, read_at, emailed_at)
        SELECT id, recipient, student_id, kind, report_id, title, body, created_at, read_at, emailed_at FROM notices_old;
    DROP TABLE notices_old;
    CREATE INDEX notices_inbox ON notices(recipient, student_id, read_at);
    CREATE INDEX notices_parent ON notices(recipient, parent_id, read_at);
    """,
    # v18: practice papers a parent made (the generator keeps the question ids so a paper can be downloaded again
    # and so later papers for the same child avoid repeating its questions).
    """
    CREATE TABLE papers (
        id          INTEGER PRIMARY KEY,
        parent_id   INTEGER NOT NULL REFERENCES parents(id) ON DELETE CASCADE,
        student_id  INTEGER NOT NULL REFERENCES students(id) ON DELETE CASCADE,
        title       TEXT NOT NULL,
        subject     TEXT NOT NULL,
        head        TEXT NOT NULL,
        layout      TEXT NOT NULL,
        warnings    TEXT NOT NULL DEFAULT '[]',
        total_marks REAL NOT NULL,
        created_at  TEXT NOT NULL
    );
    CREATE INDEX papers_student ON papers(student_id, id);
    """,
    # v19: a parent assigns a practice test to children with a date and time to finish it by. The child sees it and is
    # alerted. Notices gain the kinds for this and a link to the assignment (the table is rebuilt to allow them).
    """
    CREATE TABLE paper_assignments (
        id          INTEGER PRIMARY KEY,
        paper_id    INTEGER NOT NULL REFERENCES papers(id) ON DELETE CASCADE,
        student_id  INTEGER NOT NULL REFERENCES students(id) ON DELETE CASCADE,
        parent_id   INTEGER NOT NULL REFERENCES parents(id) ON DELETE CASCADE,
        due_at      TEXT NOT NULL,
        note        TEXT,
        status      TEXT NOT NULL DEFAULT 'assigned' CHECK (status IN ('assigned', 'done', 'cancelled')),
        assigned_at TEXT NOT NULL,
        done_at     TEXT,
        UNIQUE (paper_id, student_id)
    );
    CREATE INDEX paper_assignments_student ON paper_assignments(student_id, status, due_at);
    ALTER TABLE notices RENAME TO notices_old;
    DROP INDEX notices_inbox;
    DROP INDEX notices_parent;
    CREATE TABLE notices (
        id            INTEGER PRIMARY KEY,
        recipient     TEXT NOT NULL CHECK (recipient IN ('admin', 'child', 'parent')),
        student_id    INTEGER REFERENCES students(id) ON DELETE CASCADE,
        parent_id     INTEGER REFERENCES parents(id) ON DELETE CASCADE,
        kind          TEXT NOT NULL CHECK (kind IN ('report_received', 'report_sent', 'report_decided', 'treat_asked',
                                                    'test_assigned', 'test_due_soon', 'test_overdue', 'test_done')),
        report_id     INTEGER REFERENCES question_feedback(id) ON DELETE CASCADE,
        claim_id      INTEGER,
        assignment_id INTEGER REFERENCES paper_assignments(id) ON DELETE CASCADE,
        title         TEXT NOT NULL,
        body          TEXT NOT NULL,
        created_at    TEXT NOT NULL,
        read_at       TEXT,
        emailed_at    TEXT
    );
    INSERT INTO notices (id, recipient, student_id, parent_id, kind, report_id, claim_id, title, body, created_at, read_at, emailed_at)
        SELECT id, recipient, student_id, parent_id, kind, report_id, claim_id, title, body, created_at, read_at, emailed_at FROM notices_old;
    DROP TABLE notices_old;
    CREATE INDEX notices_inbox ON notices(recipient, student_id, read_at);
    CREATE INDEX notices_parent ON notices(recipient, parent_id, read_at);
    """,
    # v20: a child's handwritten answers to an assigned test (photos or a scan), the parent's marks for each question, and
    # the parent's marked sheet kept so grading can be learned later. A marked test also makes a finished round so the
    # progress report finds strengths and weaknesses. Notices gain "test_submitted" and "test_marked".
    """
    CREATE TABLE test_submissions (
        id            INTEGER PRIMARY KEY,
        assignment_id INTEGER NOT NULL UNIQUE REFERENCES paper_assignments(id) ON DELETE CASCADE,
        submitted_by  TEXT NOT NULL CHECK (submitted_by IN ('child', 'parent')),
        submitted_at  TEXT NOT NULL,
        note          TEXT,
        status        TEXT NOT NULL DEFAULT 'submitted' CHECK (status IN ('submitted', 'marked')),
        marked_at     TEXT,
        total_awarded REAL,
        round_id      INTEGER REFERENCES rounds(id) ON DELETE SET NULL
    );
    CREATE TABLE submission_files (
        id            INTEGER PRIMARY KEY,
        submission_id INTEGER NOT NULL REFERENCES test_submissions(id) ON DELETE CASCADE,
        kind          TEXT NOT NULL CHECK (kind IN ('answers', 'marked')),
        file_name     TEXT NOT NULL,
        stored_as     TEXT NOT NULL,
        mime          TEXT NOT NULL,
        bytes         INTEGER NOT NULL,
        sha256        TEXT NOT NULL,
        learn_ok      INTEGER NOT NULL DEFAULT 0 CHECK (learn_ok IN (0, 1)),
        uploaded_at   TEXT NOT NULL
    );
    CREATE INDEX submission_files_sub ON submission_files(submission_id, kind);
    CREATE TABLE submission_marks (
        submission_id INTEGER NOT NULL REFERENCES test_submissions(id) ON DELETE CASCADE,
        question_id   TEXT NOT NULL,
        number        INTEGER NOT NULL,
        max_marks     REAL NOT NULL,
        awarded       REAL NOT NULL,
        PRIMARY KEY (submission_id, question_id)
    );
    ALTER TABLE notices RENAME TO notices_old;
    DROP INDEX notices_inbox;
    DROP INDEX notices_parent;
    CREATE TABLE notices (
        id            INTEGER PRIMARY KEY,
        recipient     TEXT NOT NULL CHECK (recipient IN ('admin', 'child', 'parent')),
        student_id    INTEGER REFERENCES students(id) ON DELETE CASCADE,
        parent_id     INTEGER REFERENCES parents(id) ON DELETE CASCADE,
        kind          TEXT NOT NULL CHECK (kind IN ('report_received', 'report_sent', 'report_decided', 'treat_asked',
                                                    'test_assigned', 'test_due_soon', 'test_overdue', 'test_done',
                                                    'test_submitted', 'test_marked')),
        report_id     INTEGER REFERENCES question_feedback(id) ON DELETE CASCADE,
        claim_id      INTEGER,
        assignment_id INTEGER REFERENCES paper_assignments(id) ON DELETE CASCADE,
        title         TEXT NOT NULL,
        body          TEXT NOT NULL,
        created_at    TEXT NOT NULL,
        read_at       TEXT,
        emailed_at    TEXT
    );
    INSERT INTO notices (id, recipient, student_id, parent_id, kind, report_id, claim_id, assignment_id, title, body, created_at, read_at, emailed_at)
        SELECT id, recipient, student_id, parent_id, kind, report_id, claim_id, assignment_id, title, body, created_at, read_at, emailed_at FROM notices_old;
    DROP TABLE notices_old;
    CREATE INDEX notices_inbox ON notices(recipient, student_id, read_at);
    CREATE INDEX notices_parent ON notices(recipient, parent_id, read_at);
    """,
    # v21: a marked question that isn't from the question bank (passage, writing, map, diagram, or one a parent typed) can still
    # count in topic mastery: the chapter it belongs to, and the label it shows under (its section's title).
    """
    ALTER TABLE submission_marks ADD COLUMN chapter_key TEXT;
    ALTER TABLE submission_marks ADD COLUMN topic TEXT;
    """,
    # a past paper can be kept as a layout for practice tests: the flag, and the layout that was read from it (JSON)
    """
    ALTER TABLE content_sources ADD COLUMN make_layout INTEGER NOT NULL DEFAULT 0;
    ALTER TABLE content_sources ADD COLUMN layout TEXT;
    """,
    # feedback about the app itself (an idea, a problem, a question) from a parent or a child, for the owner; the owner can reply
    """
    CREATE TABLE app_feedback (
        id          INTEGER PRIMARY KEY,
        author_role TEXT NOT NULL CHECK (author_role IN ('parent', 'child')),
        parent_id   INTEGER REFERENCES parents(id) ON DELETE SET NULL,
        student_id  INTEGER REFERENCES students(id) ON DELETE SET NULL,
        kind        TEXT NOT NULL CHECK (kind IN ('problem', 'idea', 'question', 'praise', 'content')),
        text        TEXT NOT NULL,
        page        TEXT,
        device      TEXT,
        status      TEXT NOT NULL DEFAULT 'new' CHECK (status IN ('new', 'seen', 'done')),
        owner_note  TEXT,
        created_at  TEXT NOT NULL,
        updated_at  TEXT
    );
    CREATE INDEX app_feedback_status ON app_feedback(status, id);
    """,
]


def seconds_between(earlier: str, later: str) -> float:
    """How many seconds from one stored timestamp to another (a very large number if either is unreadable)."""
    from datetime import datetime

    try:
        return (datetime.fromisoformat(later) - datetime.fromisoformat(earlier)).total_seconds()
    except ValueError:
        return 1e12


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def connect(db_path: Path) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA busy_timeout = 5000")
    return conn


def _backup_before_upgrade(conn: sqlite3.Connection, db_path: Path, version: int) -> None:
    """Keep a copy of an existing database before changing its layout."""
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    target = db_path.with_name(f"{db_path.name}.before-v{version + 1}-{stamp}.bak")
    dst = sqlite3.connect(target)
    try:
        conn.backup(dst)
    finally:
        dst.close()
    print(f"Upgrading {db_path.name} from v{version}. A copy is saved as {target.name}")


def migrate(db_path: Path) -> int:
    conn = connect(db_path)
    try:
        conn.execute("PRAGMA journal_mode = WAL")
        version = conn.execute("PRAGMA user_version").fetchone()[0]
        if version > len(MIGRATIONS):
            raise RuntimeError(
                f"{db_path} is from a newer OwlMate (schema v{version}); update the app first"
            )
        if 0 < version < len(MIGRATIONS):
            _backup_before_upgrade(conn, db_path, version)
        # Foreign keys are off while the layout changes (rebuilding a table other tables point at needs
        # that), and checked afterwards so a broken link is caught rather than carried on.
        conn.execute("PRAGMA foreign_keys = OFF")
        try:
            for i in range(version, len(MIGRATIONS)):
                with conn:
                    conn.executescript(MIGRATIONS[i])
                    conn.execute(f"PRAGMA user_version = {i + 1}")
                broken = conn.execute("PRAGMA foreign_key_check").fetchall()
                if broken:
                    raise RuntimeError(f"Upgrade to v{i + 1} left {len(broken)} broken link(s) in the database")
        finally:
            conn.execute("PRAGMA foreign_keys = ON")
        return len(MIGRATIONS)
    finally:
        conn.close()


@contextmanager
def session(db_path: Path) -> Iterator[sqlite3.Connection]:
    conn = connect(db_path)
    try:
        with conn:
            yield conn
    finally:
        conn.close()


def backup(db_path: Path, backup_dir: Path) -> Path:
    """Consistent copy of the database (safe while the app is running)."""
    backup_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    target = backup_dir / f"owlmate-{stamp}.db"
    n = 1
    while target.exists():
        n += 1
        target = backup_dir / f"owlmate-{stamp}-{n}.db"
    src = connect(db_path)
    dst = sqlite3.connect(target)
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()
    return target
