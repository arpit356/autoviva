import os
import time
import threading
import unittest
from urllib.request import urlopen

try:
    from selenium import webdriver
    from selenium.webdriver.chrome.service import Service
    from selenium.webdriver.common.by import By
    from selenium.webdriver.chrome.options import Options
    from webdriver_manager.chrome import ChromeDriverManager
except Exception:
    webdriver = None

import app as app_module

class UITestCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if webdriver is None:
            raise unittest.SkipTest('selenium or webdriver-manager not installed')
        # start the Flask app in a background thread
        cls.port = 5001
        def run_app():
            app_module.app.run(port=cls.port, use_reloader=False)
        cls.server_thread = threading.Thread(target=run_app, daemon=True)
        cls.server_thread.start()
        # wait for server
        for _ in range(30):
            try:
                urlopen(f'http://127.0.0.1:{cls.port}/')
                break
            except Exception:
                time.sleep(0.2)
        # start chrome
        opts = Options()
        opts.add_argument('--headless=new')
        opts.add_argument('--no-sandbox')
        cls.driver = webdriver.Chrome(service=Service(ChromeDriverManager().install()), options=opts)
        cls.base = f'http://127.0.0.1:{cls.port}'

    @classmethod
    def tearDownClass(cls):
        if webdriver is None:
            return
        try:
            cls.driver.quit()
        except Exception:
            pass

    def test_signup_flow_ui(self):
        # open signup
        self.driver.get(self.base + '/signup')
        # fill required fields
        self.driver.find_element(By.ID, 'username').send_keys('uiuser')
        self.driver.find_element(By.ID, 'password').send_keys('secret')
        self.driver.find_element(By.CSS_SELECTOR, 'button[type="submit"], button').click()
        time.sleep(0.5)
        # after success, should redirect to home
        self.assertIn(self.base, self.driver.current_url)

    def test_login_invalid_ui(self):
        self.driver.get(self.base + '/login')
        self.driver.find_element(By.ID, 'username').send_keys('nouser')
        self.driver.find_element(By.ID, 'password').send_keys('nopass')
        self.driver.find_element(By.CSS_SELECTOR, 'button[type="submit"], button').click()
        time.sleep(0.5)
        # message div shows error
        msg = self.driver.find_element(By.ID, 'message').text
        self.assertTrue('Invalid' in msg or 'failed' in msg.lower() or 'required' in msg.lower())

if __name__ == '__main__':
    unittest.main()
