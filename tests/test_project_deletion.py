import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from fastapi import HTTPException
from fastapi.testclient import TestClient
import app


class ProjectDeletionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name).resolve()
        self.patch = patch.object(app, 'DATA', self.root)
        self.patch.start()
        self.pid = 'a' * 32
        self.folder = self.root / self.pid
        self.folder.mkdir()
        app.save(self.folder, dict(id=self.pid, name='Saved project', segments=[],
            clips=[dict(id='b'*32, start=0, end=10)], words=[], exports=['export.mp4'],
            word_edits={'word': 'Corrected'}))
        (self.folder/'source.mp4').write_bytes(b'source fixture')
        (self.folder/'export.mp4').write_bytes(b'export fixture')
        self.records = patch.object(app.publisher, 'records', {})
        self.records.start()
        app.jobs.pop(self.pid, None)

    def tearDown(self):
        app.jobs.pop(self.pid, None)
        self.records.stop()
        self.patch.stop()
        self.temp.cleanup()

    def test_delete_and_restore_preserve_every_file_and_other_library_data(self):
        for name in ('models', 'models-local', 'publishing'):
            (self.root/name).mkdir()
            (self.root/name/'keep').write_bytes(b'untouched')
        before = {f.name: f.read_bytes() for f in self.folder.iterdir()}
        app.jobs[self.pid] = dict(status='done')
        with TestClient(app.app, base_url='http://127.0.0.1') as client:
            self.assertEqual(client.delete('/api/projects/'+self.pid).status_code, 200)
            self.assertEqual(client.get('/api/projects').json(), [])
            self.assertEqual(client.get('/api/projects/'+self.pid).status_code, 404)
            self.assertEqual(client.get('/api/trash').json(), [dict(id=self.pid, name='Saved project')])
            self.assertEqual(client.post('/api/trash/'+self.pid+'/restore', json={}).status_code, 200)
            self.assertEqual(client.get('/api/trash').json(), [])
            self.assertEqual(client.get('/api/projects/'+self.pid).status_code, 200)
        self.assertNotIn(self.pid, app.jobs)
        self.assertEqual(before, {f.name:f.read_bytes() for f in self.folder.iterdir()})
        for name in ('models', 'models-local', 'publishing'):
            self.assertEqual((self.root/name/'keep').read_bytes(), b'untouched')

    def test_processing_and_uploads_block_only_their_project(self):
        for state in ('queued', 'running'):
            app.jobs[self.pid] = dict(status=state)
            with self.assertRaises(HTTPException) as caught: app.delete_project(self.pid)
            self.assertEqual(caught.exception.status_code, 409)
        app.jobs.pop(self.pid)
        for state in ('queued', 'uploading', 'processing'):
            app.publisher.records['upload'] = dict(pid=self.pid, state=state)
            with self.assertRaises(HTTPException) as caught: app.delete_project(self.pid)
            self.assertEqual(caught.exception.status_code, 409)
        app.publisher.records['upload'] = dict(pid='b'*32, state='uploading')
        app.delete_project(self.pid)

    def test_invalid_ids_missing_projects_and_restore_collision(self):
        for pid in ('../models', 'models', 'z'*32, 'b'*32):
            with self.assertRaises(HTTPException): app.delete_project(pid)
            with self.assertRaises(HTTPException): app.restore_project(pid)
        app.delete_project(self.pid)
        self.folder.mkdir()
        with self.assertRaises(HTTPException) as caught: app.restore_project(self.pid)
        self.assertEqual(caught.exception.status_code, 409)
        self.assertTrue((self.root/'.trash'/self.pid/'source.mp4').is_file())

    def test_move_failure_keeps_project_and_job_history(self):
        app.jobs[self.pid] = dict(status='done')
        with patch.object(Path, 'rename', side_effect=PermissionError('open video')):
            with self.assertRaises(HTTPException) as caught: app.delete_project(self.pid)
        self.assertEqual(caught.exception.status_code, 409)
        self.assertTrue(self.folder.is_dir())
        self.assertEqual(app.jobs[self.pid]['status'], 'done')

    def test_queued_work_cannot_start_after_delete(self):
        app.delete_project(self.pid)
        with patch.object(app.pool, 'submit') as submit:
            with self.assertRaises(HTTPException): app.submit(self.pid, 'analyze', app.Analyze())
            submit.assert_not_called()
        with patch.object(app.publisher, 'accounts', return_value={'instagram':{}}), patch.object(app.publisher.pool, 'submit') as submit:
            with self.assertRaises(HTTPException):
                app.publisher.enqueue(self.pid, 'c'*32+'.mp4', app.PublishPlan(consent=True, destinations=[dict(platform='instagram')]))
            submit.assert_not_called()

    def test_linked_project_or_trash_cannot_escape_library(self):
        # Windows junctions are available without enabling symlink privileges.
        import subprocess
        outside=self.root/'other'; outside.mkdir()
        app.save(outside, dict(id='b'*32, name='Outside'))
        link=self.root/('b'*32)
        r=subprocess.run(['cmd','/c','mklink','/J',str(link),str(outside)],capture_output=True)
        if r.returncode: self.skipTest('Directory junctions unavailable')
        try:
            with self.assertRaises(HTTPException): app.delete_project('b'*32)
            self.assertTrue((outside/'project.json').is_file())
        finally:
            link.rmdir()  # Remove only the junction itself, never its target.

    def test_upload_rechecks_project_after_concurrent_deletion(self):
        file='c'*32+'.mp4'
        p=app.read(self.folder);p['exports']=[file];app.save(self.folder,p)
        (self.folder/file).write_bytes(b'export fixture')
        def delete_during_validation():
            app.delete_project(self.pid)
            return {'instagram':dict(account_id='test',label='Test account')}
        with patch.object(app.publisher, 'accounts', side_effect=delete_during_validation), patch.object(app.publisher.pool, 'submit') as submit:
            with self.assertRaises(HTTPException):
                app.publisher.enqueue(self.pid,file,app.PublishPlan(consent=True,destinations=[dict(platform='instagram')]))
            submit.assert_not_called()
        self.assertEqual(app.publisher.records,{})

    def test_permanent_delete_requires_confirmation_and_only_removes_trash(self):
        model=self.root/'models';model.mkdir();(model/'keep').write_bytes(b'model')
        app.delete_project(self.pid)
        with TestClient(app.app, base_url='http://127.0.0.1') as client:
            route='/api/trash/'+self.pid
            self.assertEqual(client.delete(route).status_code,422)
            self.assertEqual(client.request('DELETE',route,json={'confirmed':False}).status_code,400)
            self.assertEqual(len(client.get('/api/trash').json()),1)
            self.assertEqual(client.request('DELETE',route,json={'confirmed':True}).status_code,200)
            self.assertEqual(client.get('/api/trash').json(),[])
            self.assertEqual(client.post(route+'/restore',json={}).status_code,404)
        self.assertFalse((self.root/'.trash'/self.pid).exists())
        self.assertEqual((model/'keep').read_bytes(),b'model')

    def test_permanent_delete_rejects_active_projects_invalid_ids_and_active_uploads(self):
        confirmed=app.PermanentDelete(confirmed=True)
        for pid in (self.pid,'../models','models','b'*32):
            with self.assertRaises(HTTPException) as caught: app.permanently_delete_project(pid,confirmed)
            self.assertEqual(caught.exception.status_code,404)
        self.assertTrue(self.folder.is_dir())
        app.delete_project(self.pid)
        app.publisher.records['upload']=dict(pid=self.pid,state='uploading')
        with self.assertRaises(HTTPException) as caught: app.permanently_delete_project(self.pid,confirmed)
        self.assertEqual(caught.exception.status_code,409)
        self.assertTrue((self.root/'.trash'/self.pid/'source.mp4').is_file())

    def test_partial_delete_failure_keeps_project_visible_for_retry(self):
        app.delete_project(self.pid)
        def partial_failure(folder, **kwargs):
            (folder/'project.json').unlink()
            raise PermissionError('file open')
        with patch('app.shutil.rmtree',side_effect=partial_failure):
            with self.assertRaises(HTTPException) as caught:
                app.permanently_delete_project(self.pid,app.PermanentDelete(confirmed=True))
        self.assertEqual(caught.exception.status_code,409)
        self.assertEqual(app.deleted_projects(),[dict(id=self.pid,name='Saved project')])
        app.permanently_delete_project(self.pid,app.PermanentDelete(confirmed=True))
        self.assertEqual(app.deleted_projects(),[])

    def test_permanent_delete_rejects_nested_windows_junctions_before_removing_files(self):
        import subprocess
        app.delete_project(self.pid)
        folder=self.root/'.trash'/self.pid
        outside=self.root/'keep';outside.mkdir();(outside/'keep.txt').write_bytes(b'keep')
        link=folder/'linked'
        r=subprocess.run(['cmd','/c','mklink','/J',str(link),str(outside)],capture_output=True)
        if r.returncode:self.skipTest('Directory junctions unavailable')
        try:
            with self.assertRaises(HTTPException) as caught:
                app.permanently_delete_project(self.pid,app.PermanentDelete(confirmed=True))
            self.assertEqual(caught.exception.status_code,409)
            self.assertEqual((outside/'keep.txt').read_bytes(),b'keep')
            self.assertTrue((folder/'source.mp4').is_file())
        finally:link.rmdir()

    def test_permanent_delete_removes_readonly_files_without_touching_neighbors(self):
        import stat
        app.delete_project(self.pid)
        folder=self.root/'.trash'/self.pid
        (folder/'source.mp4').chmod(stat.S_IREAD)
        nested=folder/'previews';nested.mkdir()
        (nested/'preview.mp4').write_bytes(b'preview')
        (nested/'preview.mp4').chmod(stat.S_IREAD)
        nested.chmod(stat.S_IREAD)
        folder.chmod(stat.S_IREAD)
        neighbor=self.root/'keep.mp4';neighbor.write_bytes(b'keep')
        app.permanently_delete_project(self.pid,app.PermanentDelete(confirmed=True))
        self.assertFalse(folder.exists())
        self.assertEqual(neighbor.read_bytes(),b'keep')
