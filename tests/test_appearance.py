import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
import app


class AppearanceTests(unittest.TestCase):
    def test_theme_is_saved_and_applied_before_page_load(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(app,'DATA',Path(temp)):
            with TestClient(app.app, base_url='http://127.0.0.1') as client:
                self.assertEqual(client.get('/api/preferences').json(),{'theme':'light'})
                self.assertIn('data-theme="light"',client.get('/').text)
                self.assertEqual(client.post('/api/preferences',json={'theme':'dark'}).status_code,200)
            # A new client reads disk instead of relying on browser-origin storage.
            with TestClient(app.app, base_url='http://127.0.0.1') as client:
                self.assertEqual(client.get('/api/preferences').json(),{'theme':'dark'})
                response=client.get('/')
                self.assertIn('data-theme="dark"',response.text)
                self.assertEqual(response.headers['cache-control'],'no-store')
                self.assertEqual(client.post('/api/preferences',json={'theme':'light'}).json(),{'theme':'light'})

    def test_invalid_preferences_do_not_get_injected_into_html(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(app,'DATA',Path(temp)), TestClient(app.app, base_url='http://127.0.0.1') as client:
            path=Path(temp)/'ui-settings.json'
            for value in ('not JSON','{"theme":"<script>bad</script>"}'):
                path.write_text(value,encoding='utf-8')
                self.assertEqual(client.get('/api/preferences').json(),{'theme':'light'})
                self.assertIn('data-theme="light"',client.get('/').text)
                self.assertNotIn('<script>bad</script>',client.get('/').text)
            self.assertEqual(client.post('/api/preferences',json={'theme':'invalid'}).status_code,422)

    def test_failed_save_preserves_previous_choice(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(app,'DATA',Path(temp)), TestClient(app.app, base_url='http://127.0.0.1') as client:
            client.post('/api/preferences',json={'theme':'dark'})
            with patch.object(Path,'replace',side_effect=PermissionError('locked')):
                self.assertEqual(client.post('/api/preferences',json={'theme':'light'}).status_code,503)
            self.assertEqual(client.get('/api/preferences').json(),{'theme':'dark'})
