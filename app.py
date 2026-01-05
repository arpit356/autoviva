from flask import Flask, render_template, request, jsonify, session, g, redirect, url_for
import os
from dotenv import load_dotenv, find_dotenv
from openai import OpenAI
import sqlite3
import uuid
import re
from werkzeug.security import generate_password_hash, check_password_hash
from types import SimpleNamespace
import json


# Load environment variables (robustly)
dotenv_path = find_dotenv()
if dotenv_path:
    load_dotenv(dotenv_path)
else:
    # Fallback to default behavior
    load_dotenv()

# Initialize Flask app
app = Flask(__name__)
# Secret key for sessions (set a strong key via FLASK_SECRET_KEY in production)
app.secret_key = os.getenv("FLASK_SECRET_KEY", "dev-secret")

# SQLite database path
DATABASE = os.path.join(os.path.dirname(__file__), "data.db")

# DB helpers
def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DATABASE)
        g.db.row_factory = sqlite3.Row
    return g.db

@app.teardown_appcontext
def close_db(exception):
    db = g.pop("db", None)
    if db is not None:
        db.close()

# Parse AI output into candidate items
def parse_candidates(text):
    # Split on lines that start a numbered item like '1.' or '2.'
    parts = re.split(r'\n\s*\d+\.\s*', text)
    parts = [p.strip() for p in parts if p.strip()]
    candidates = []
    for p in parts:
        m = re.search(r'Project Title[:\-]?\s*(.+)', p, re.IGNORECASE)
        title = m.group(1).strip() if m else p.splitlines()[0].strip()
        candidates.append({"title": title, "content": p})
    return candidates

# ---- Embedding helpers ----

def get_embedding(text):
    """Return embedding vector (list of floats) for text using OpenAI embeddings."""
    # Model choice: small embedding model
    resp = client.embeddings.create(model="text-embedding-3-small", input=text)
    # response format: resp.data[0].embedding
    emb = resp.data[0].embedding
    return emb


def cosine_similarity(a, b):
    """Compute cosine similarity between two vectors."""
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    mag_a = sum(x * x for x in a) ** 0.5
    mag_b = sum(y * y for y in b) ** 0.5
    if mag_a == 0 or mag_b == 0:
        return 0.0
    return dot / (mag_a * mag_b)

# Initialize OpenAI client
api_key = os.getenv("OPENAI_API_KEY")
if not api_key:
    # Non-secret diagnostic to help local debugging
    dotenv_found = bool(dotenv_path)
    related_env_vars = [k for k in os.environ.keys() if 'OPENAI' in k.upper()]
    raise RuntimeError(
        "OPENAI_API_KEY environment variable not set. "
        f"(.env found: {dotenv_found}, related env var names: {related_env_vars}). "
        "Set OPENAI_API_KEY in your environment or in a .env file."
    )
client = OpenAI(api_key=api_key)

# Test mode: provide a fake client that returns canned responses and embeddings
if os.getenv("TEST_MODE") == "1":
    class _FakeResponses:
        @staticmethod
        def create(*args, **kwargs):
            output_text = """
1. Project Title: Smart Irrigation System
Problem Statement: Smart irrigation description...

2. Project Title: Campus Navigation App
Problem Statement: Campus navigation description...

3. Project Title: Waste Segregation Robot
Problem Statement: Waste segregation description...

4. Project Title: Energy Usage Dashboard
Problem Statement: Energy dashboard description...

5. Project Title: Student Attendance via Face Mask
Problem Statement: Attendance description...
"""
            return SimpleNamespace(output_text=output_text)

    class _FakeEmbeddings:
        @staticmethod
        def create(*args, **kwargs):
            return SimpleNamespace(data=[SimpleNamespace(embedding=[0.01, 0.02, 0.03])])

    class _FakeClient:
        responses = _FakeResponses
        embeddings = _FakeEmbeddings

    client = _FakeClient()


def current_user():
    """Return username if logged in, otherwise None."""
    uid = session.get('user_id')
    if not uid:
        return None
    db = get_db()
    row = db.execute('SELECT username FROM users WHERE id = ?', (uid,)).fetchone()
    return row['username'] if row else None


@app.route("/")
def home():
    # Ensure anonymous session uid exists so history works for non-logged-in users
    if 'user_id' not in session and 'uid' not in session:
        session['uid'] = uuid.uuid4().hex
    return render_template("index.html", username=current_user())


@app.route('/signup', methods=['GET', 'POST'])
def signup():
    if request.method == 'GET':
        return render_template('signup.html')
    data = request.json if request.is_json else request.form
    username = data.get('username')
    password = data.get('password')
    full_name = data.get('full_name')
    course = data.get('course')
    branch = data.get('branch')
    semester = data.get('semester')
    domain = data.get('domain')

    if not username or not password:
        return jsonify({'error': 'Username and password required'}), 400
    db = get_db()
    try:
        pw_hash = generate_password_hash(password)
        cur = db.execute('INSERT INTO users (username, password_hash, full_name, course, branch, semester, domain) VALUES (?, ?, ?, ?, ?, ?, ?)', (username, pw_hash, full_name, course, branch, semester, domain))
        db.commit()
        # log user in
        row = db.execute('SELECT id FROM users WHERE username = ?', (username,)).fetchone()
        new_user_id = row['id']
        # Migrate anonymous recs (session uid) to this new user
        anon_uid = session.pop('uid', None)
        if anon_uid:
            db.execute('UPDATE recs SET user_id = ? WHERE user_id = ?', (new_user_id, anon_uid))
            db.commit()
        session['user_id'] = new_user_id
        # Return also new user info for front-end usage
        return jsonify({'ok': True, 'user': {'id': new_user_id, 'username': username, 'full_name': full_name}})
    except sqlite3.IntegrityError:
        return jsonify({'error': 'Username already exists'}), 400


@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'GET':
        return render_template('login.html')
    data = request.json if request.is_json else request.form
    username = data.get('username')
    password = data.get('password')
    if not username or not password:
        return jsonify({'error': 'Username and password required'}), 400
    db = get_db()
    row = db.execute('SELECT id, password_hash FROM users WHERE username = ?', (username,)).fetchone()
    if not row or not check_password_hash(row['password_hash'], password):
        return jsonify({'error': 'Invalid credentials'}), 401
    old_anon = session.pop('uid', None)
    session['user_id'] = row['id']
    # Migrate any anonymous recs (if present) into this user account
    if old_anon:
        db.execute('UPDATE recs SET user_id = ? WHERE user_id = ?', (row['id'], old_anon))
        db.commit()
    return jsonify({'ok': True})


@app.route('/logout')
def logout():
    session.pop('user_id', None)
    return redirect(url_for('home'))


@app.route("/recommend", methods=["POST"])
def recommend_project():
    try:
        data = request.json or {}

        course = data.get("course")
        branch = data.get("branch")
        semester = data.get("semester")
        domain = data.get("domain")
        different = bool(data.get("different", False))

        # Basic validation
        if not course or not branch or not semester or not domain:
            return jsonify({"error": "All fields are required"}), 400

        # Ensure user id in session
        if "uid" not in session:
            session["uid"] = uuid.uuid4().hex
        user_id = session["uid"]

        # Prompt: generate 5 distinct project ideas numbered 1-5
        prompt = f"""
You are a senior academic project guide.

Generate 5 distinct academic project ideas (number them 1 to 5). For each idea, start with a line:
Project Title: <title>
Then include the following sections:
- Problem Statement:
- Abstract:
- Objectives:
- Module Description:
- Technology Stack:
- Viva Questions with Answers (5 questions)

Separate each idea with a blank line. Student details:
Course: {course}
Branch: {branch}
Semester: {semester}
Domain of Interest: {domain}

Respond ONLY with the 5 items (numbered) — do NOT include additional commentary or code.
"""

        # OpenAI API call
        response = client.responses.create(
            model="gpt-4o-mini",
            input=prompt,
            temperature=0.8,
            max_output_tokens=1000
        )

        text = response.output_text or ""

        # Parse candidates
        candidates = parse_candidates(text)

        if not candidates:
            return jsonify({"error": "Could not parse ideas from AI response."}), 500

        db = get_db()
        # Get user's previous stored embedding vectors
        cur = db.execute("SELECT title, embedding FROM recs WHERE user_id = ?", (user_id,))
        prev = []
        for row in cur.fetchall():
            if row["embedding"]:
                try:
                    import json
                    prev_emb = json.loads(row["embedding"])
                    prev.append(prev_emb)
                except Exception:
                    continue

        # Compute embeddings for candidates titles and pick one with low similarity to previous embeddings
        scored = []
        for c in candidates:
            try:
                emb = get_embedding(c["title"])
            except Exception:
                emb = None
            # compute max similarity to previous embeddings
            max_sim = 0.0
            if emb and prev:
                max_sim = max(cosine_similarity(emb, p) for p in prev)
            scored.append((max_sim, c, emb))

        # Sort by lowest max_sim (prefer less similar to previous items)
        scored.sort(key=lambda x: x[0])

        chosen = None
        for max_sim, c, emb in scored:
            # threshold, e.g., consider anything with sim < 0.85 as new
            if max_sim < 0.85:
                chosen = (c, emb)
                break

        if chosen is None:
            # all too similar; pick the least similar
            chosen = (scored[0][1], scored[0][2])
            note = " (repeat)"
        else:
            note = ""

        chosen_c, chosen_emb = chosen

        # Store chosen recommendation with embedding
        import json
        db.execute(
            "INSERT INTO recs (user_id, title, content, embedding) VALUES (?, ?, ?, ?)",
            (user_id, chosen_c["title"], chosen_c["content"], json.dumps(chosen_emb) if chosen_emb else None)
        )
        db.commit()

        # Return full set of candidates so frontend can present options (title + preview)
        candidates_out = []
        for c in candidates:
            preview = (c['content'][:300] + '...') if len(c['content']) > 300 else c['content']
            candidates_out.append({'title': c['title'], 'preview': preview, 'content': c['content']})

        return jsonify({"result": chosen_c["content"] + note, "candidates": candidates_out, "chosen_title": chosen_c['title']})

    except Exception as e:
        app.logger.exception("recommend_project failed")
        return jsonify({"error": "AI service temporarily unavailable"}), 500


@app.route('/history', methods=['GET'])
def history_list():
    """Return list of user's past recommendations (id, title, created_at, preview)."""
    # prefer logged-in user id, otherwise session uid
    user_id = session.get('user_id') or session.get('uid')
    if not user_id:
        return jsonify({'history': []})
    db = get_db()
    rows = db.execute("SELECT id, title, content, created_at FROM recs WHERE user_id = ? ORDER BY created_at DESC", (user_id,)).fetchall()
    history = []
    for r in rows:
        preview = (r['content'][:300] + '...') if len(r['content']) > 300 else r['content']
        history.append({'id': r['id'], 'title': r['title'], 'preview': preview, 'created_at': r['created_at']})
    return jsonify({'history': history})


@app.route('/history/<int:rec_id>', methods=['GET'])
def history_detail(rec_id):
    """Return full content for a stored recommendation, only if it belongs to the session user."""
    user_id = session.get('user_id') or session.get('uid')
    if not user_id:
        return jsonify({'error': 'Not found'}), 404
    db = get_db()
    row = db.execute("SELECT id, title, content, created_at FROM recs WHERE id = ? AND user_id = ?", (rec_id, user_id)).fetchone()
    if not row:
        return jsonify({'error': 'Not found'}), 404
    return jsonify({'id': row['id'], 'title': row['title'], 'content': row['content'], 'created_at': row['created_at']})


@app.route('/select', methods=['POST'])
def select_candidate():
    """Store user-selected candidate (title + content) as a chosen recommendation."""
    data = request.json or {}
    title = data.get('title')
    content = data.get('content')
    if not title or not content:
        return jsonify({'error': 'title and content required'}), 400
    # ensure user id exists
    if 'user_id' not in session and 'uid' not in session:
        session['uid'] = uuid.uuid4().hex
    user_id = session.get('user_id') or session.get('uid')
    # compute embedding for title
    try:
        emb = get_embedding(title)
    except Exception:
        emb = None
    db = get_db()
    db.execute("INSERT INTO recs (user_id, title, content, embedding) VALUES (?, ?, ?, ?)", (user_id, title, content, json.dumps(emb) if emb else None))
    db.commit()
    return jsonify({'ok': True, 'stored': title})


if __name__ == "__main__":
    app.run(debug=True)
