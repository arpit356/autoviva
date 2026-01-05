import sqlite3
import os

DB_PATH = os.path.join(os.path.dirname(__file__), "data.db")

conn = sqlite3.connect(DB_PATH)
cur = conn.cursor()
# Create table with embedding column (TEXT JSON) if it doesn't exist
cur.execute("""
CREATE TABLE IF NOT EXISTS recs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id TEXT NOT NULL,
    title TEXT NOT NULL,
    content TEXT NOT NULL,
    embedding TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
)
""")
# Create users table if missing
cur.execute("""
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    full_name TEXT,
    course TEXT,
    branch TEXT,
    semester TEXT,
    domain TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
)
""")
# If embedding column is missing in older DBs, ALTER TABLE to add it
cur.execute("PRAGMA table_info(recs)")
cols = [row[1] for row in cur.fetchall()]
if 'embedding' not in cols:
    try:
        cur.execute("ALTER TABLE recs ADD COLUMN embedding TEXT")
        print("Added 'embedding' column to recs table")
    except Exception:
        # ignore if can't alter (old SQLite versions) — table was created above for new DBs
        pass

conn.commit()
conn.close()
print(f"Initialized database at {DB_PATH}")