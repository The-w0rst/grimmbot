"""Private, restart-safe judgement cases. No deadlines, network or AI calls."""
from dataclasses import dataclass
from pathlib import Path
import os
import secrets
import sqlite3

DB_PATH = Path(__file__).resolve().parents[1] / "config" / "judge_cases.sqlite3"
PERSONAS = {"grimm", "bloom", "curse"}
MAX_SUBJECT = 200
MAX_STATEMENT = 1600


class JudgeCaseError(ValueError):
    """Expected workflow error with no private case contents."""


@dataclass(frozen=True)
class Case:
    id: str
    guild_id: int
    persona: str
    user1: int
    user2: int
    subject: str
    parent_id: str | None
    state: str
    statement1: str | None
    statement2: str | None
    verdict: str | None

    def participant(self, user_id):
        return user_id in (self.user1, self.user2)

    def submitted(self, user_id):
        if not self.participant(user_id):
            raise JudgeCaseError("No case found for you on this bot.")
        if self.state == "decided":
            return True
        if user_id == self.user1:
            return self.statement1 is not None
        if user_id == self.user2:
            return self.statement2 is not None
        raise JudgeCaseError("No case found for you on this bot.")


class JudgeCaseStore:
    def __init__(self, path=None):
        self.path = Path(path) if path else DB_PATH

    def _connect(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        # New stores are private to the local OS user; do not alter existing ACLs.
        try:
            fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        except FileExistsError:
            pass
        else:
            os.close(fd)
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("PRAGMA secure_delete=ON")
        db.executescript("""
            CREATE TABLE IF NOT EXISTS judge_cases (
                id TEXT PRIMARY KEY,
                guild_id INTEGER NOT NULL,
                persona TEXT NOT NULL,
                user1 INTEGER NOT NULL,
                user2 INTEGER NOT NULL,
                pair_low INTEGER NOT NULL,
                pair_high INTEGER NOT NULL,
                subject TEXT NOT NULL,
                subject_key TEXT NOT NULL,
                parent_id TEXT UNIQUE REFERENCES judge_cases(id),
                state TEXT NOT NULL CHECK (state IN ('pending','decided','cancelled')),
                statement1 TEXT,
                statement2 TEXT,
                verdict TEXT,
                CHECK (user1 != user2)
            );
            CREATE UNIQUE INDEX IF NOT EXISTS judge_original_issue
                ON judge_cases(guild_id, pair_low, pair_high, subject_key)
                WHERE parent_id IS NULL;
        """)
        return db

    @staticmethod
    def _case(row):
        return Case(**{field: row[field] for field in Case.__dataclass_fields__})

    def _lookup(self, db, case_id, persona, user_id):
        row = db.execute(
            "SELECT * FROM judge_cases WHERE id=? AND persona=? AND (user1=? OR user2=?)",
            (case_id.strip().lower(), persona, user_id, user_id),
        ).fetchone()
        if not row:
            raise JudgeCaseError("No case found for you on this bot.")
        return self._case(row)

    def _insert(self, db, guild, persona, user1, user2, subject, parent_id=None):
        case_id = secrets.token_hex(8)
        low, high = sorted((user1, user2))
        db.execute(
            """INSERT INTO judge_cases
            (id,guild_id,persona,user1,user2,pair_low,pair_high,subject,subject_key,parent_id,state)
            VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
            (case_id, guild, persona, user1, user2, low, high,
             subject, " ".join(subject.casefold().split()), parent_id, "pending"),
        )
        return self._case(db.execute("SELECT * FROM judge_cases WHERE id=?", (case_id,)).fetchone())

    def create(self, guild, persona, user1, user2, subject):
        subject = subject.strip()
        if persona not in PERSONAS or not guild or user1 == user2:
            raise JudgeCaseError("Choose two different members in the same server.")
        if not subject or len(subject) > MAX_SUBJECT:
            raise JudgeCaseError(f"Use a brief subject of 1–{MAX_SUBJECT} characters.")
        low, high = sorted((user1, user2))
        subject_key = " ".join(subject.casefold().split())
        db = self._connect()
        try:
            with db:
                db.execute("BEGIN IMMEDIATE")
                row = db.execute(
                    """SELECT * FROM judge_cases WHERE guild_id=? AND pair_low=? AND pair_high=?
                       AND subject_key=? AND parent_id IS NULL""",
                    (guild, low, high, subject_key),
                ).fetchone()
                if row:
                    return self._case(row), False
                return self._insert(db, guild, persona, user1, user2, subject), True
        finally:
            db.close()

    def get(self, case_id, persona, user_id):
        db = self._connect()
        try:
            return self._lookup(db, case_id, persona, user_id)
        finally:
            db.close()

    def list(self, persona, user_id):
        db = self._connect()
        try:
            rows = db.execute(
                """SELECT * FROM judge_cases WHERE persona=? AND (user1=? OR user2=?)
                   ORDER BY state='pending' DESC, rowid DESC""",
                (persona, user_id, user_id),
            ).fetchall()
            return [self._case(row) for row in rows]
        finally:
            db.close()

    def submit(self, case_id, persona, user_id, statement, decide):
        statement = statement.strip()
        if not statement or len(statement) > MAX_STATEMENT:
            raise JudgeCaseError(f"Write a statement of 1–{MAX_STATEMENT} characters.")
        db = self._connect()
        try:
            with db:
                db.execute("BEGIN IMMEDIATE")
                case = self._lookup(db, case_id, persona, user_id)
                if case.state != "pending":
                    return case, case.state
                if case.submitted(user_id):
                    return case, "duplicate"
                column = "statement1" if user_id == case.user1 else "statement2"
                db.execute(f"UPDATE judge_cases SET {column}=? WHERE id=?", (statement, case.id))
                case = self._lookup(db, case_id, persona, user_id)
                if case.statement1 is not None and case.statement2 is not None:
                    verdict = decide(case.statement1, case.statement2)
                    # Appeal requests require fresh statements. Keep only the durable receipt
                    # and verdict once a decision is made; discard raw private submissions.
                    db.execute("UPDATE judge_cases SET state='decided', verdict=?, statement1=NULL, statement2=NULL WHERE id=?",
                               (verdict, case.id))
                    return self._lookup(db, case_id, persona, user_id), "resolved"
                return case, "saved"
        finally:
            db.close()

    def cancel(self, case_id, persona, user_id):
        db = self._connect()
        try:
            with db:
                db.execute("BEGIN IMMEDIATE")
                case = self._lookup(db, case_id, persona, user_id)
                if case.state == "cancelled":
                    return case, False
                if case.state != "pending":
                    raise JudgeCaseError("Only a pending case can be cancelled.")
                # A declined/cancelled case retains its identity, not intimate statements.
                db.execute(
                    "UPDATE judge_cases SET state='cancelled', statement1=NULL, statement2=NULL WHERE id=?",
                    (case.id,),
                )
                return self._lookup(db, case_id, persona, user_id), True
        finally:
            db.close()

    def appeal(self, case_id, persona, user_id):
        db = self._connect()
        try:
            with db:
                db.execute("BEGIN IMMEDIATE")
                case = self._lookup(db, case_id, persona, user_id)
                if case.state != "decided" or case.parent_id is not None:
                    raise JudgeCaseError("Only an original decided case can be appealed once.")
                row = db.execute("SELECT * FROM judge_cases WHERE parent_id=?", (case.id,)).fetchone()
                if row:
                    return self._case(row), False
                # A new case code requires both participants to explicitly opt in again.
                return self._insert(db, case.guild_id, case.persona, case.user1, case.user2,
                                    case.subject, parent_id=case.id), True
        finally:
            db.close()
