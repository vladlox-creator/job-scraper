"""Keep every listing and the result of every run in a SQLite file."""
import sqlite3
from datetime import UTC, datetime

FIELDS = ["source", "id", "title", "company", "location", "remote", "salary_min", "salary_max",
          "currency", "skills", "tags", "posted_at", "first_seen", "last_seen", "still_listed", "url"]


def now():
    return datetime.now(UTC).isoformat(timespec="seconds")


def open_db(path):
    db = sqlite3.connect(path)
    db.row_factory = sqlite3.Row  # rows with column names
    db.execute(f"CREATE TABLE IF NOT EXISTS jobs ({', '.join(FIELDS)}, PRIMARY KEY (source, id))")
    db.execute("CREATE TABLE IF NOT EXISTS runs (time, source, found, broken, error)")
    known = {column["name"] for column in db.execute("PRAGMA table_info(jobs)")}
    for field in FIELDS:  # a database from an older version gets the new columns
        if field not in known:
            db.execute(f"ALTER TABLE jobs ADD COLUMN {field}")
    return db


def save_jobs(db, jobs, time=None):
    """Add new jobs and update known ones. first_seen never changes, last_seen always does."""
    time = time or now()
    names, values = ", ".join(FIELDS), ", ".join(f":{field}" for field in FIELDS)
    updates = ", ".join(f"{field} = excluded.{field}" for field in FIELDS if field != "first_seen")
    with db:  # commit everything, or nothing if there is an error
        db.executemany(
            f"INSERT INTO jobs ({names}) VALUES ({values}) ON CONFLICT (source, id) DO UPDATE SET {updates}",
            [{**job, "first_seen": time, "last_seen": time, "still_listed": True} for job in jobs])


def mark_gone(db, source, time):
    """Mark the jobs that the site no longer lists. time is when the last good run of this site started."""
    with db:
        db.execute("UPDATE jobs SET still_listed = 0 WHERE source = ? AND last_seen < ?", [source, time])


def count_jobs(db, source):
    return db.execute("SELECT COUNT(*) FROM jobs WHERE source = ?", [source]).fetchone()[0]


def load_jobs(db):
    rows = db.execute("SELECT * FROM jobs ORDER BY posted_at DESC, source, id")
    # SQLite stores True as 1. Rows from an older version have no skills and no still_listed
    return [{**{field: row[field] for field in FIELDS},
             "remote": bool(row["remote"]), "skills": row["skills"] or "",
             "still_listed": row["still_listed"] != 0} for row in rows]


def save_run(db, source, found, broken, error):
    with db:
        db.execute("INSERT INTO runs VALUES (?, ?, ?, ?, ?)", [now(), source, found, broken, error])


def usual_count(db, source):
    """How many listings this source gave on average in its last 5 good runs."""
    return db.execute("SELECT AVG(found) FROM (SELECT found FROM runs WHERE source = ? AND error IS NULL "
                      "ORDER BY rowid DESC LIMIT 5)", [source]).fetchone()[0]
