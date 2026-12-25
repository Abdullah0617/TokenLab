from contextlib import contextmanager
import json
import os
from pathlib import Path
import re
import secrets
import sqlite3
import time


SECRET_PATTERNS = [
    re.compile(r"(?i)(\b(?:authorization|password|api[_-]?key|access[_-]?token|secret)\s*[:=]\s*)(?:bearer\s+)?[^\s,;]+"),
    re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9_]{20,}|github_pat_[A-Za-z0-9_]{20,}|sk-[A-Za-z0-9_-]{20,})\b"),
]


def redact(value: str, known_secret: str = "") -> str:
    if known_secret:
        value = value.replace(known_secret, "[REDACTED]")
    value = SECRET_PATTERNS[0].sub(r"\1[REDACTED]", value)
    return SECRET_PATTERNS[1].sub("[REDACTED]", value)


class EvidenceStore:
    def __init__(self, directory: Path, session: str, ttl: int, secret: str = ""):
        directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.path = directory / "evidence.sqlite3"
        if not self.path.exists():
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
                os.close(fd)
            except FileExistsError:
                pass
        self.session = session
        self.ttl = ttl
        self.secret = secret
        with self.connect() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS evidence (
                  ref TEXT PRIMARY KEY, session TEXT NOT NULL, expires REAL NOT NULL,
                  repo TEXT NOT NULL, lines TEXT NOT NULL)""")
            db.execute("DELETE FROM evidence WHERE expires <= ?", (time.time(),))

    @contextmanager
    def connect(self):
        db = sqlite3.connect(self.path)
        try:
            with db:
                yield db
        finally:
            db.close()

    def put(self, repo: str, lines: list[dict]) -> str:
        ref = secrets.token_urlsafe(24)
        cleaned = [
            {key: redact(value, self.secret) if isinstance(value, str) else value
             for key, value in line.items()}
            for line in lines
        ]
        with self.connect() as db:
            db.execute(
                "INSERT INTO evidence VALUES (?, ?, ?, ?, ?)",
                (ref, self.session, time.time() + self.ttl, repo, json.dumps(cleaned)),
            )
        return ref

    def get(self, ref: str, offset: int, limit: int, authorize) -> dict:
        if offset < 0 or not 1 <= limit <= 100:
            raise ValueError("offset must be nonnegative and limit must be 1–100")
        with self.connect() as db:
            row = db.execute(
                "SELECT repo, lines FROM evidence WHERE ref=? AND session=? AND expires>?",
                (ref, self.session, time.time()),
            ).fetchone()
        if row is None:
            raise PermissionError("evidence unavailable or expired")
        authorize(row[0])
        lines = json.loads(row[1])
        page = []
        size = 0
        for line in lines[offset:offset + limit]:
            line = dict(line)
            encoded = json.dumps(line, ensure_ascii=True).encode()
            if len(encoded) > 12000:
                line["text"] = line.get("text", "")[:1800]
                line["line_truncated"] = True
                encoded = json.dumps(line, ensure_ascii=True).encode()
            if size + len(encoded) > 24000:
                break
            page.append(line)
            size += len(encoded)
        next_offset = offset + len(page)
        return {
            "ref": ref, "offset": offset, "lines": page, "total_lines": len(lines),
            "truncated": next_offset < len(lines) or any(line.get("line_truncated") for line in page),
            "next_offset": next_offset if next_offset < len(lines) else None,
        }

