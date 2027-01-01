"""The rewards screens' API: a student's stars, badges and treats, and the parent's side (setting treats,
giving them, and reading a child's rewards)."""

from __future__ import annotations

import sqlite3
from datetime import date
from typing import Any, Callable

from fastapi import Depends, FastAPI, HTTPException
from pydantic import BaseModel, Field

from . import db, rewards


class TreatIn(BaseModel):
    title: str = Field(min_length=1, max_length=80)
    cost: int = Field(ge=1, le=10000)
    student_id: int | None = None  # None: for every one of this parent's children


class TreatEdit(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=80)
    cost: int | None = Field(default=None, ge=1, le=10000)
    active: bool | None = None


class DecideIn(BaseModel):
    decision: str = Field(pattern="^(given|declined)$")
    note: str = Field(default="", max_length=300)


def register(
    app: FastAPI, *, settings: Any, current_child: Callable[..., sqlite3.Row], current_parent: Callable[..., sqlite3.Row],
    child_of: Callable[..., sqlite3.Row], today: Callable[[], date], notify_parent: Callable[..., None],
) -> None:
    def treat_view(r: sqlite3.Row, available: int | None = None, pending: set[int] | None = None) -> dict[str, Any]:
        out = {"id": r["id"], "title": r["title"], "cost": r["cost"], "active": bool(r["active"]), "student_id": r["student_id"]}
        if available is not None:
            out["can_afford"] = available >= r["cost"]
            out["asked"] = r["id"] in (pending or set())
        return out

    def claim_view(r: sqlite3.Row, child_name: str | None = None) -> dict[str, Any]:
        out = {"id": r["id"], "title": r["title"], "cost": r["cost"], "status": r["status"], "note": r["note"],
               "created_at": r["created_at"], "decided_at": r["decided_at"], "student_id": r["student_id"]}
        if child_name is not None:
            out["child"] = child_name
        return out

    def treats_for(conn: sqlite3.Connection, student: sqlite3.Row) -> list[sqlite3.Row]:
        return conn.execute(
            "SELECT * FROM reward_items WHERE parent_id = ? AND (student_id IS NULL OR student_id = ?) AND active = 1"
            " ORDER BY cost, id", (student["parent_id"], student["id"])).fetchall()

    def full_summary(conn: sqlite3.Connection, student: sqlite3.Row) -> dict[str, Any]:
        s = rewards.summary(conn, student, today())
        pending = {r["item_id"] for r in conn.execute(
            "SELECT item_id FROM reward_claims WHERE student_id = ? AND status = 'requested'", (student["id"],))}
        s["treats"] = [treat_view(r, s["available"], pending) for r in treats_for(conn, student)]
        s["claims"] = [claim_view(r) for r in conn.execute(
            "SELECT * FROM reward_claims WHERE student_id = ? ORDER BY id DESC LIMIT 15", (student["id"],))]
        s["quick_wins"] = rewards.quick_wins(conn, student, today(), s, s["treats"])
        return s

    # ---- the student ------------------------------------------------------------------------------

    @app.get("/api/rewards")
    def my_rewards(student: sqlite3.Row = Depends(current_child)) -> dict[str, Any]:
        with db.session(settings.db_path) as conn:
            return full_summary(conn, student)

    @app.post("/api/rewards/treats/{item_id}/ask", status_code=201)
    def ask_for_treat(item_id: int, student: sqlite3.Row = Depends(current_child)) -> dict[str, Any]:
        with db.session(settings.db_path) as conn:
            item = next((r for r in treats_for(conn, student) if r["id"] == item_id), None)
            if item is None:
                raise HTTPException(404, "No such treat")
            if conn.execute("SELECT 1 FROM reward_claims WHERE student_id = ? AND item_id = ? AND status = 'requested'",
                            (student["id"], item_id)).fetchone():
                raise HTTPException(409, "You already asked for that one. Your parent will see it.")
            if rewards.totals(conn, student["id"])["available"] < item["cost"]:
                raise HTTPException(409, "You need more stars for that treat. Keep practising!")
            cur = conn.execute(
                "INSERT INTO reward_claims (student_id, item_id, title, cost, status, created_at) VALUES (?, ?, ?, ?, 'requested', ?)",
                (student["id"], item_id, item["title"], item["cost"], db.now()))
            stars = rewards.totals(conn, student["id"])["balance"]
            notify_parent(
                conn, student["parent_id"], "treat_asked", f"{student['first_name']} would like “{item['title']}”",
                f"{student['first_name']} asked for “{item['title']}” ({item['cost']} stars) and has {stars} stars. "
                "Open Rewards to give it, or say not today. The stars stay held until you decide.", claim_id=cur.lastrowid)
            return claim_view(conn.execute("SELECT * FROM reward_claims WHERE id = ?", (cur.lastrowid,)).fetchone())

    @app.delete("/api/rewards/claims/{claim_id}", status_code=204)
    def cancel_claim(claim_id: int, student: sqlite3.Row = Depends(current_child)) -> None:
        with db.session(settings.db_path) as conn:
            n = conn.execute(
                "UPDATE reward_claims SET status = 'cancelled', decided_at = ? WHERE id = ? AND student_id = ? AND status = 'requested'",
                (db.now(), claim_id, student["id"])).rowcount
            if not n:
                raise HTTPException(404, "No such request")
            conn.execute("UPDATE notices SET read_at = COALESCE(read_at, ?) WHERE claim_id = ? AND kind = 'treat_asked'", (db.now(), claim_id))

    # ---- the parent -------------------------------------------------------------------------------

    @app.get("/api/parent/rewards")
    def parent_rewards(parent: sqlite3.Row = Depends(current_parent)) -> dict[str, Any]:
        with db.session(settings.db_path) as conn:
            kids = conn.execute("SELECT * FROM students WHERE parent_id = ? ORDER BY id", (parent["id"],)).fetchall()
            names = {k["id"]: k["first_name"] for k in kids}
            children = []
            for k in kids:
                t = rewards.totals(conn, k["id"])
                children.append({"id": k["id"], "first_name": k["first_name"], "available": t["available"], "balance": t["balance"],
                                 "level": rewards.level_of(t["lifetime"]), "streak": rewards.streak(conn, k["id"], today())})
            items = conn.execute("SELECT * FROM reward_items WHERE parent_id = ? ORDER BY active DESC, cost, id", (parent["id"],)).fetchall()
            marks = ",".join("?" * len(names)) or "NULL"
            claims = conn.execute(f"SELECT * FROM reward_claims WHERE student_id IN ({marks}) ORDER BY (status = 'requested') DESC, id DESC LIMIT 40",
                                  list(names)).fetchall()
            return {
                "children": children,
                "treats": [{**treat_view(r), "for": names.get(r["student_id"]) if r["student_id"] else None} for r in items],
                "requests": [claim_view(c, names.get(c["student_id"])) for c in claims],
            }

    @app.get("/api/parent/children/{child_id}/rewards")
    def child_rewards(child_id: int, parent: sqlite3.Row = Depends(current_parent)) -> dict[str, Any]:
        with db.session(settings.db_path) as conn:
            return full_summary(conn, child_of(conn, parent, child_id))

    def own_item(conn: sqlite3.Connection, parent: sqlite3.Row, item_id: int) -> sqlite3.Row:
        r = conn.execute("SELECT * FROM reward_items WHERE id = ? AND parent_id = ?", (item_id, parent["id"])).fetchone()
        if r is None:
            raise HTTPException(404, "No such treat")
        return r

    @app.post("/api/parent/rewards/treats", status_code=201)
    def add_treat(body: TreatIn, parent: sqlite3.Row = Depends(current_parent)) -> dict[str, Any]:
        with db.session(settings.db_path) as conn:
            if body.student_id is not None:
                child_of(conn, parent, body.student_id)
            n = conn.execute("SELECT COUNT(*) FROM reward_items WHERE parent_id = ? AND active = 1", (parent["id"],)).fetchone()[0]
            if n >= 30:
                raise HTTPException(409, "That is the most treats at once (30). Remove one first.")
            cur = conn.execute("INSERT INTO reward_items (parent_id, student_id, title, cost, created_at) VALUES (?, ?, ?, ?, ?)",
                               (parent["id"], body.student_id, body.title.strip(), body.cost, db.now()))
            return treat_view(conn.execute("SELECT * FROM reward_items WHERE id = ?", (cur.lastrowid,)).fetchone())

    @app.patch("/api/parent/rewards/treats/{item_id}")
    def edit_treat(item_id: int, body: TreatEdit, parent: sqlite3.Row = Depends(current_parent)) -> dict[str, Any]:
        with db.session(settings.db_path) as conn:
            r = own_item(conn, parent, item_id)
            conn.execute("UPDATE reward_items SET title = ?, cost = ?, active = ? WHERE id = ?",
                         ((body.title or r["title"]).strip(), body.cost or r["cost"],
                          int(body.active) if body.active is not None else r["active"], item_id))
            return treat_view(own_item(conn, parent, item_id))

    @app.delete("/api/parent/rewards/treats/{item_id}", status_code=204)
    def remove_treat(item_id: int, parent: sqlite3.Row = Depends(current_parent)) -> None:
        with db.session(settings.db_path) as conn:
            own_item(conn, parent, item_id)
            conn.execute("UPDATE reward_claims SET status = 'cancelled', decided_at = ? WHERE item_id = ? AND status = 'requested'",
                         (db.now(), item_id))
            conn.execute("DELETE FROM reward_items WHERE id = ?", (item_id,))

    @app.post("/api/parent/rewards/claims/{claim_id}")
    def decide_claim(claim_id: int, body: DecideIn, parent: sqlite3.Row = Depends(current_parent)) -> dict[str, Any]:
        with db.session(settings.db_path) as conn:
            c = conn.execute(
                "SELECT c.* FROM reward_claims c JOIN students s ON s.id = c.student_id WHERE c.id = ? AND s.parent_id = ?",
                (claim_id, parent["id"])).fetchone()
            if c is None:
                raise HTTPException(404, "No such request")
            if c["status"] != "requested":
                raise HTTPException(409, "That request was already dealt with.")
            now = db.now()
            if body.decision == "given":
                if rewards.totals(conn, c["student_id"])["balance"] < c["cost"]:
                    raise HTTPException(409, "They no longer have enough stars for that.")
                rewards.add_event(conn, c["student_id"], "spent", -c["cost"], str(claim_id), today().isoformat(), now)
            conn.execute("UPDATE reward_claims SET status = ?, note = ?, decided_at = ? WHERE id = ?",
                         (body.decision, body.note.strip() or None, now, claim_id))
            conn.execute("UPDATE notices SET read_at = COALESCE(read_at, ?) WHERE claim_id = ? AND kind = 'treat_asked'", (now, claim_id))
            return claim_view(conn.execute("SELECT * FROM reward_claims WHERE id = ?", (claim_id,)).fetchone())
