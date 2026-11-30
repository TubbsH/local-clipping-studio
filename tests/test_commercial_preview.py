import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
import app
import studio
from product import NAME, VERSION
from tools.stage_customer_build import stage, audit


class CommercialPreviewTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name)
        self.data=patch.object(app,'DATA',self.root);self.data.start()
        self.download=patch.object(studio,'_download',{'status':'idle','message':'Ready'});self.download.start()
        self.client=TestClient(app.app,base_url='http://127.0.0.1')

    def tearDown(self):
        self.client.close();self.download.stop();self.data.stop();self.temp.cleanup()

    def test_setup_and_dismissal_survive_restart_without_altering_projects(self):
        private=self.root/'project.json';private.write_text('private sample')
        state=self.client.get('/api/studio').json()
        self.assertEqual(state['name'],NAME);self.assertEqual(state['version'],VERSION)
        self.assertFalse(state['welcome_dismissed'])
        self.assertEqual(self.client.post('/api/studio/welcome',json={'dismissed':True}).status_code,200)
        self.assertTrue(self.client.get('/api/studio').json()['welcome_dismissed'])
        self.assertEqual(private.read_text(),'private sample')

    def test_model_cache_requires_both_files(self):
        folder=self.root/'models-local'/'base';folder.mkdir(parents=True)
        (folder/'model.bin').write_bytes(b'fixture')
        self.assertFalse(studio.cached_model(self.root,'base'))
        (folder/'config.json').write_text('{}')
        self.assertTrue(studio.cached_model(self.root,'base'))

    def test_customer_default_library_remains_outside_install_and_compatible(self):
        import desktop
        import os
        with patch.dict(os.environ,{'LOCALAPPDATA':str(self.root),'LOCAL_CLIP_DATA':''}),patch.object(desktop.sys,'frozen',True,create=True),patch.object(desktop.sys,'executable',str(self.root/'install'/'Local Clipping Studio.exe')):
            self.assertEqual(desktop.data_directory(),self.root/'LocalClipStudio'/'data')

    def test_model_setup_is_explicit_queued_and_deduplicated(self):
        with patch.object(app.pool,'submit') as queue:
            self.assertEqual(self.client.post('/api/studio/models',json={'model':'base'}).status_code,200)
            self.assertEqual(self.client.post('/api/studio/models',json={'model':'small'}).status_code,409)
            queue.assert_called_once_with(studio.prepare_model,'base')
        with patch.object(app,'speech_model',side_effect=RuntimeError('secret-file-path')):
            studio.prepare_model('base')
        state=self.client.get('/api/studio').json()
        self.assertEqual(state['download']['status'],'error')
        self.assertNotIn('secret-file-path',json.dumps(state))
        self.assertEqual(self.client.post('/api/studio/models',json={'model':'invalid'}).status_code,422)

    def test_diagnostics_exclude_private_content_and_paths(self):
        (self.root/'project.json').write_text('PRIVATE TITLE AND TRANSCRIPT')
        response=self.client.get('/api/studio/diagnostics')
        self.assertEqual(response.status_code,200)
        self.assertIn('attachment',response.headers['content-disposition'])
        self.assertNotIn(str(self.root),response.text)
        self.assertNotIn('PRIVATE TITLE',response.text)
        self.assertNotIn('download',response.json())

    def test_browser_origin_and_host_are_restricted(self):
        self.assertEqual(self.client.get('/',headers={'host':'attacker.example'}).status_code,400)
        for headers in ({'Origin':'https://evil.example'},{'Origin':'null'},
                        {'Origin':'http://127.0.0.1:9999'},{'Sec-Fetch-Site':'cross-site'}):
            self.assertEqual(self.client.post('/api/studio/welcome',json={'dismissed':True},headers=headers).status_code,403)
        self.assertFalse(self.client.get('/api/studio').json()['welcome_dismissed'])
        self.assertEqual(self.client.post('/api/studio/welcome',json={'dismissed':True},headers={'Origin':'http://127.0.0.1'}).status_code,200)

    def test_customer_stage_excludes_personal_state_and_preserves_runtime_data(self):
        source=self.root/'build';source.mkdir();target=self.root/'customer'
        (source/f'{NAME}.exe').write_bytes(b'test executable')
        (source/'desktop-config.json').write_text('private library path')
        (source/'data').mkdir();(source/'data'/'project.json').write_text('private project')
        runtime=source/'_internal'/'data';runtime.mkdir(parents=True);(runtime/'required.bin').write_bytes(b'asset')
        result=stage(source,target)
        self.assertTrue(result['private_state_scan_passed'])
        self.assertFalse((target/'data').exists());self.assertFalse((target/'desktop-config.json').exists())
        self.assertTrue((target/'_internal'/'data'/'required.bin').is_file())
        self.assertTrue((target/'SHA256SUMS.txt').is_file())
        self.assertEqual(result['status'],'ready')
        self.assertEqual(result['release_blockers'],[])
        self.assertTrue((target/'RELEASE_AUDIT.json').is_file())
        with self.assertRaises(FileExistsError):stage(source,target)


if __name__=='__main__':unittest.main()
