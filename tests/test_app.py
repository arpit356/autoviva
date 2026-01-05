import os
import tempfile
import json
import sqlite3
import unittest
from types import SimpleNamespace
from unittest.mock import patch

# Ensure we can import app module
import app as app_module

class AppTestCase(unittest.TestCase):
    def setUp(self):
        # Use a temporary DB for tests
        self.db_fd, self.db_path = tempfile.mkstemp()
        os.close(self.db_fd)
        app_module.DATABASE = self.db_path
        # create table
        conn = sqlite3.connect(self.db_path)
        conn.execute("""
CREATE TABLE IF NOT EXISTS recs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id TEXT NOT NULL,
    title TEXT NOT NULL,
    content TEXT NOT NULL,
    embedding TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
)
""")
        conn.execute("""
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
        conn.commit()
        conn.close()
        app_module.app.testing = True
        self.client = app_module.app.test_client()

    def tearDown(self):
        try:
            os.unlink(self.db_path)
        except Exception:
            pass

    def fake_responses_create(self, *args, **kwargs):
        # Return an object with output_text attribute containing 5 numbered items
        output_text = """
1. Project Title: Smart Irrigation System
Problem Statement: ...

2. Project Title: Campus Navigation App
Problem Statement: ...

3. Project Title: Waste Segregation Robot
Problem Statement: ...

4. Project Title: Energy Usage Dashboard
Problem Statement: ...

5. Project Title: Student Attendance via Face Mask
Problem Statement: ...
"""
        return SimpleNamespace(output_text=output_text)

    def fake_embeddings_create(self, *args, **kwargs):
        # Return an object with data list containing a SimpleNamespace with embedding
        emb = [0.01, 0.02, 0.03]
        return SimpleNamespace(data=[SimpleNamespace(embedding=emb)])

    @patch('app.client.responses.create')
    @patch('app.client.embeddings.create')
    def test_recommend_and_history(self, mock_emb_create, mock_resp_create):
        mock_resp_create.side_effect = self.fake_responses_create
        mock_emb_create.side_effect = self.fake_embeddings_create

        # Send recommend request
        resp = self.client.post('/recommend', json={
            'course': 'BTech', 'branch': 'CS', 'semester': '6', 'domain': 'AI'
        })
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertIn('result', data)

        # Check DB has one row for the session
        # extract session cookie
        cookie = resp.headers.get('Set-Cookie')
        # Now fetch history (session preserved by test client)
        resp2 = self.client.get('/history')
        self.assertEqual(resp2.status_code, 200)
        hist = resp2.get_json()
        self.assertIn('history', hist)
        self.assertTrue(len(hist['history']) >= 1)

        # Fetch the detail of the first history item
        rec_id = hist['history'][0]['id']
        resp3 = self.client.get(f'/history/{rec_id}')
        self.assertEqual(resp3.status_code, 200)
        detail = resp3.get_json()
        self.assertIn('content', detail)

    @patch('app.client.responses.create')
    @patch('app.client.embeddings.create')
    def test_signup_and_migrate_anonymous_recs(self, mock_emb_create, mock_resp_create):
        mock_resp_create.side_effect = self.fake_responses_create
        mock_emb_create.side_effect = self.fake_embeddings_create

        # make anonymous recommendation
        resp = self.client.post('/recommend', json={
            'course': 'BTech', 'branch': 'CS', 'semester': '6', 'domain': 'AI'
        })
        self.assertEqual(resp.status_code, 200)
        # history should have one item for anon session
        resp2 = self.client.get('/history')
        hist = resp2.get_json()
        self.assertTrue(len(hist['history']) >= 1)

        # signup (migrate anon recs)
        resp3 = self.client.post('/signup', json={'username': 'testuser', 'password': 'secret', 'full_name': 'Test User'})
        self.assertEqual(resp3.status_code, 200)
        j = resp3.get_json()
        self.assertTrue(j.get('ok'))
        user_id = j['user']['id']

        # After signup, history should still return the same items (now under user)
        resp4 = self.client.get('/history')
        hist2 = resp4.get_json()
        self.assertTrue(len(hist2['history']) >= 1)

        # verify DB entries point to this user
        conn = sqlite3.connect(self.db_path)
        cur = conn.execute('SELECT user_id FROM recs LIMIT 1').fetchone()
        conn.close()
        self.assertEqual(str(user_id), str(cur[0]))

    def test_select_endpoint_saves(self):
        # don't call OpenAI here; just POST /select directly
        resp = self.client.post('/select', json={'title': 'Manual', 'content': 'Manual content'})
        self.assertEqual(resp.status_code, 200)
        j = resp.get_json()
        self.assertTrue(j.get('ok'))
        # history should include it
        resp2 = self.client.get('/history')
        hist = resp2.get_json()
        titles = [h['title'] for h in hist['history']]
        self.assertIn('Manual', titles)

if __name__ == '__main__':
    unittest.main()
