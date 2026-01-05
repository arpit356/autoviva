import os
import tempfile
import sqlite3
import unittest
from unittest.mock import patch

import app as app_module

class AuthTestCase(unittest.TestCase):
    def setUp(self):
        # Use a temporary DB for tests
        self.db_fd, self.db_path = tempfile.mkstemp()
        os.close(self.db_fd)
        app_module.DATABASE = self.db_path
        # create tables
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

    def test_signup_missing_fields(self):
        resp = self.client.post('/signup', json={'username': 'uonly'})
        self.assertEqual(resp.status_code, 400)
        self.assertIn('error', resp.get_json())

        resp2 = self.client.post('/signup', json={'password': 'ponly'})
        self.assertEqual(resp2.status_code, 400)

    def test_signup_duplicate_username(self):
        resp = self.client.post('/signup', json={'username': 'dup', 'password': 'p'})
        self.assertEqual(resp.status_code, 200)
        resp2 = self.client.post('/signup', json={'username': 'dup', 'password': 'p2'})
        self.assertEqual(resp2.status_code, 400)
        self.assertIn('error', resp2.get_json())

    def test_login_missing_fields(self):
        resp = self.client.post('/login', json={'username': 'uonly'})
        self.assertEqual(resp.status_code, 400)
        resp2 = self.client.post('/login', json={'password': 'ponly'})
        self.assertEqual(resp2.status_code, 400)

    def test_login_invalid_credentials(self):
        # create a user
        self.client.post('/signup', json={'username': 'user1', 'password': 'secret'})
        # wrong pw
        resp = self.client.post('/login', json={'username': 'user1', 'password': 'wrong'})
        self.assertEqual(resp.status_code, 401)
        self.assertIn('error', resp.get_json())

if __name__ == '__main__':
    unittest.main()
