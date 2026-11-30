import json
import shutil
import subprocess
import tempfile
import unittest
import os
import sys
from pathlib import Path
from unittest.mock import patch

import av
from fastapi.testclient import TestClient
import app
from media_prepare import prepare_video


class StudioUpgradeTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name)
        self.data=patch.object(app,'DATA',self.root);self.data.start()
        self.job_patch=patch.object(app,'jobs',{});self.job_patch.start()
        self.pid='a'*32;self.cid='b'*32;self.folder=self.root/self.pid;self.folder.mkdir()
        self.p=dict(id=self.pid,name='Original project',clips=[dict(id=self.cid,start=10,end=12,title='Moment')],
                    segments=[],words=[],exports=[],word_edits={})
        app.save(self.folder,self.p)

    def tearDown(self):
        self.job_patch.stop();self.data.stop();self.temp.cleanup()

    def fixture(self,path,codec='libx264',audio='aac'):
        command=[app.ffmpeg(),'-v','error','-y','-f','lavfi','-i','color=blue:s=160x90:r=10:d=1',
                 '-f','lavfi','-i','sine=frequency=440:duration=1','-c:v',codec,'-pix_fmt','yuv420p','-c:a',audio,str(path)]
        result=subprocess.run(command,capture_output=True,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        self.assertEqual(result.returncode,0,result.stderr.decode(errors='replace'))

    def test_compatible_video_is_remuxed_and_original_is_not_modified(self):
        original=self.folder/'uploaded-source.mkv';target=self.folder/'source.mp4';self.fixture(original)
        before=original.read_bytes()
        messages=[]
        with patch('media_prepare.subprocess.Popen',wraps=subprocess.Popen) as run:
            metadata=prepare_video(original,target,app.ffmpeg(),messages.append)
        command=run.call_args.args[0]
        self.assertEqual(messages[0],'Preparing playable MP4…')
        self.assertIn('-progress',command)
        self.assertEqual(command[command.index('-c:v')+1],'copy')
        self.assertEqual(before,original.read_bytes())
        self.assertAlmostEqual(metadata['duration'],1,delta=.1)
        with av.open(str(target)) as media:self.assertIn('mp4',media.format.name)

    def test_unsupported_codec_is_converted_to_browser_video_and_audio(self):
        original=self.folder/'uploaded-source.avi';self.fixture(original,'mpeg4','pcm_s16le')
        target=self.folder/'source.mp4';prepare_video(original,target,app.ffmpeg(),lambda _:None)
        with av.open(str(target)) as media:
            self.assertEqual(media.streams.video[0].codec_context.name,'h264')
            self.assertEqual(media.streams.video[0].codec_context.format.name,'yuv420p')
            self.assertEqual(media.streams.audio[0].codec_context.name,'aac')
        self.assertTrue(original.is_file())

    def test_invalid_video_keeps_the_upload(self):
        original=self.folder/'uploaded-source.mp4';original.write_bytes(b'not a video')
        with self.assertRaises(ValueError):prepare_video(original,self.folder/'source.mp4',app.ffmpeg(),lambda _:None)
        self.assertEqual(original.read_bytes(),b'not a video')
        self.assertFalse((self.folder/'source.mp4').exists())

    def test_upload_queues_preparation_instead_of_mislabeling_the_container(self):
        with patch.object(app.pool,'submit') as queue,TestClient(app.app, base_url='http://127.0.0.1') as client:
            response=client.post('/api/projects',files={'file':('camera.MKV',b'fixture upload','video/x-matroska')})
        self.assertEqual(response.status_code,200)
        p=response.json();folder=self.root/p['id']
        self.assertFalse(p['source_ready']);self.assertEqual(p['uploaded_source'],'uploaded-source.mkv')
        self.assertEqual((folder/p['uploaded_source']).read_bytes(),b'fixture upload')
        self.assertFalse((folder/'source.mp4').exists())
        self.assertEqual(queue.call_args.args,(app.import_task,p['id']))

    def test_local_import_and_failure_retry_preserve_data(self):
        original=self.folder/'uploaded-source.mkv';self.fixture(original)
        self.p.update(source_ready=False,uploaded_source=original.name);app.save(self.folder,self.p)
        with patch('app.prepare_video',side_effect=ValueError('Try again')),patch('app.logging.exception'):
            app.import_task(self.pid)
        self.assertTrue(original.exists());self.assertFalse(app.read(self.folder)['source_ready'])
        with patch.object(app.pool,'submit') as queue:
            app.retry_import(self.pid)
            self.assertEqual(queue.call_args.args,(app.import_task,self.pid))
        app.import_task(self.pid)
        p=app.read(self.folder)
        self.assertTrue(p['source_ready']);self.assertEqual(p['name'],'Original project')
        self.assertEqual(p['clips'],self.p['clips']);self.assertNotIn('uploaded_source',p)
        self.assertTrue((self.folder/'source.mp4').is_file());self.assertFalse(original.exists())

    def test_repair_keeps_original_and_saved_clip_data(self):
        # An older build could have named a Matroska upload source.mp4.
        original=self.folder/'source.mp4';mkv=self.folder/'fixture.mkv';self.fixture(mkv);mkv.rename(original)
        before=original.read_bytes();self.p['word_edits']={'word':'Correction'};app.save(self.folder,self.p)
        app.task(self.pid,'repair-playback',None)
        self.assertEqual(app.jobs[self.pid]['status'],'done')
        self.assertEqual((self.folder/'source-before-playback-repair.mp4').read_bytes(),before)
        p=app.read(self.folder);self.assertEqual(p['word_edits'],{'word':'Correction'});self.assertEqual(p['clips'],self.p['clips'])
        with av.open(str(original)) as media:self.assertIn('mp4',media.format.name)

    def test_repair_rolls_back_if_replacing_source_fails(self):
        original=self.folder/'source.mp4';original.write_bytes(b'original')
        def fake_prepare(source,target,*args):target.write_bytes(b'prepared');return {}
        with patch('app.prepare_video',side_effect=fake_prepare),patch.object(Path,'replace',side_effect=PermissionError('file open')),patch('app.logging.exception'):
            app.task(self.pid,'repair-playback',None)
        self.assertEqual(app.jobs[self.pid]['status'],'error')
        self.assertEqual(original.read_bytes(),b'original')

    def test_rename_validates_and_preserves_all_other_project_fields(self):
        with TestClient(app.app, base_url='http://127.0.0.1') as client:
            response=client.patch('/api/projects/'+self.pid,json={'name':'  My   podcast  '})
            self.assertEqual(response.status_code,200);self.assertEqual(response.json()['name'],'My podcast')
            for name in ('   ','x'*161):self.assertEqual(client.patch('/api/projects/'+self.pid,json={'name':name}).status_code,422)
            app.jobs[self.pid]={'status':'running'}
            self.assertEqual(client.patch('/api/projects/'+self.pid,json={'name':'Blocked'}).status_code,409)
        p=app.read(self.folder);self.assertEqual(p['name'],'My podcast');self.assertEqual(p['clips'],self.p['clips'])

    def test_corrupt_project_does_not_break_library_and_stays_recoverable(self):
        bad=self.root/('c'*32);bad.mkdir();(bad/'project.json').write_text('{broken',encoding='utf-8')
        with TestClient(app.app, base_url='http://127.0.0.1') as client:
            rows=client.get('/api/projects').json();self.assertEqual(len(rows),2)
            broken=next(row for row in rows if row['id']==bad.name);self.assertTrue(broken['metadata_error'])
            self.assertEqual(client.get('/api/projects/'+bad.name).status_code,409)
            self.assertEqual(client.get('/api/projects/'+self.pid).status_code,200)
            self.assertEqual(client.delete('/api/projects/'+bad.name).status_code,200)
            self.assertEqual(client.get('/api/trash').json()[0]['id'],bad.name)
            self.assertEqual(client.post('/api/trash/'+bad.name+'/restore',json={}).status_code,200)
        self.assertEqual((bad/'project.json').read_text(),'{broken')

    def test_custom_project_name_survives_a_link_import_retry(self):
        self.p.update(source_url='https://www.youtube.com/watch?v=abcdefghijk',import_quality=720,source_ready=False)
        app.save(self.folder,self.p)
        app.rename_project(self.pid,app.ProjectName(name='My chosen title'))
        with patch('app.download_video',return_value={'name':'Platform video title','duration':60}):
            app.import_task(self.pid)
        self.assertEqual(app.read(self.folder)['name'],'My chosen title')

    def captions(self):
        self.p.update(words=[dict(id='before',start=0,end=1,text='Outside'),dict(id='one',start=10,end=11,text='Original'),
                             dict(id='two',start=11.2,end=12.4,text='second'),dict(id='after',start=14,end=15,text='After')],
                      word_edits={'one':'Corrected'})
        app.save(self.folder,self.p)

    def test_srt_vtt_and_text_use_saved_corrections_and_clip_relative_times(self):
        self.captions()
        with TestClient(app.app, base_url='http://127.0.0.1') as client:
            base=f'/api/projects/{self.pid}/captions?start=10.5&end=12&clip_id={self.cid}'
            srt=client.get(base+'&format=srt')
            self.assertEqual(srt.status_code,200)
            self.assertIn('00:00:00,000 --> 00:00:01,500',srt.text)
            self.assertIn('Corrected second',srt.text);self.assertNotIn('Outside',srt.text);self.assertNotIn('After',srt.text)
            self.assertIn('attachment',srt.headers['content-disposition'])
            vtt=client.get(base+'&format=vtt').text
            self.assertTrue(vtt.startswith('WEBVTT\n\n'));self.assertIn('00:00:01.500',vtt)
            self.assertEqual(client.get(base+'&format=txt').text,'Corrected second\n')

    def test_caption_exports_reject_missing_captions_invalid_ranges_and_unknown_clip(self):
        with TestClient(app.app, base_url='http://127.0.0.1') as client:
            base=f'/api/projects/{self.pid}/captions'
            self.assertEqual(client.get(base+'?start=0&end=5').status_code,409)
            for query in ('start=-1&end=5','start=1&end=1','start=0&end=601','start=nan&end=5'):
                self.assertEqual(client.get(base+'?'+query).status_code,400)
            self.assertEqual(client.get(base+'?start=0&end=5&clip_id=missing').status_code,404)
            self.assertEqual(client.get(base+'?start=0&end=5&format=html').status_code,422)
        self.assertEqual(app.subtitle_time(59.9996),'00:01:00,000')

    def test_legacy_segment_captions_and_vtt_text_escaping(self):
        self.p['segments']=[dict(start=8,end=15,text='Legacy caption')];app.save(self.folder,self.p)
        with TestClient(app.app, base_url='http://127.0.0.1') as client:
            result=client.get(f'/api/projects/{self.pid}/captions?start=10&end=12').text
            self.assertIn('00:00:00,000 --> 00:00:02,000',result);self.assertIn('Legacy caption',result)
            self.captions();self.p['word_edits']={'one':'<hello & goodbye>'};app.save(self.folder,self.p)
            result=client.get(f'/api/projects/{self.pid}/captions?start=10&end=12&format=vtt').text
            self.assertIn('&lt;hello &amp; goodbye&gt;',result)

    def test_waveform_returns_normalized_peaks_for_a_range(self):
        self.fixture(self.folder/'source.mp4')
        with TestClient(app.app, base_url='http://127.0.0.1') as client:
            data=client.get(f'/api/projects/{self.pid}/waveform?start=0&end=1&points=100').json()
            self.assertEqual(len(data['peaks']),100)
            self.assertTrue(all(0<=v<=1 for v in data['peaks']));self.assertGreater(max(data['peaks']),.5)
            for query in ('start=5&end=1','start=0&end=4000','start=0&end=1&points=5'):
                self.assertEqual(client.get(f'/api/projects/{self.pid}/waveform?{query}').status_code,400)

    def test_finished_export_downloads_as_named_attachment(self):
        (self.folder/'abc123def.mp4').write_bytes(b'mp4-bytes');(self.folder/'preview-x.mp4').write_bytes(b'preview')
        self.p.update(exports=['abc123def.mp4'],clip_previews={self.cid:dict(file='preview-x.mp4',key='k')},
                      export_details={'abc123def.mp4':dict(created_at='2026-01-01T00:00:00+00:00',settings=dict(title='Best moment! #1',clip_id=self.cid))})
        app.save(self.folder,self.p)
        with TestClient(app.app, base_url='http://127.0.0.1') as client:
            response=client.get(f'/media/{self.pid}/abc123def.mp4?download=1')
            self.assertEqual(response.status_code,200);self.assertEqual(response.content,b'mp4-bytes')
            self.assertIn('attachment',response.headers['content-disposition'])
            self.assertIn('Best-moment-1-abc123.mp4',response.headers['content-disposition'])
            inline=client.get(f'/media/{self.pid}/abc123def.mp4')
            self.assertNotIn('attachment',inline.headers.get('content-disposition',''))
            self.assertEqual(client.get(f'/media/{self.pid}/preview-x.mp4?download=1').status_code,404)
            self.assertEqual(client.get(f'/media/{self.pid}/source.mp4?download=1').status_code,404)
            self.assertEqual(client.get(f'/media/{self.pid}/missing.mp4?download=1').status_code,404)

    def test_atomic_save_retries_transient_file_lock(self):
        original=Path.replace;attempts=[]
        def replace(path,target):
            attempts.append(path)
            if len(attempts)==1:raise PermissionError('indexer lock')
            return original(path,target)
        with patch.object(Path,'replace',new=replace),patch('app.time.sleep') as sleep:
            app.save(self.folder,{**self.p,'name':'Updated'})
        self.assertEqual(len(attempts),2);sleep.assert_called_once()
        self.assertEqual(app.read(self.folder)['name'],'Updated')

    def test_failed_atomic_save_keeps_previous_manifest(self):
        before=(self.folder/'project.json').read_bytes()
        with patch.object(Path,'replace',side_effect=PermissionError('locked')),patch('app.time.sleep'):
            with self.assertRaises(PermissionError):app.save(self.folder,{**self.p,'name':'Pending'})
        self.assertEqual((self.folder/'project.json').read_bytes(),before)
        self.assertEqual(json.loads((self.folder/'project.tmp').read_text())['name'],'Pending')

    @unittest.skipUnless(os.name=='nt','Windows desktop lock')
    def test_second_desktop_launch_reports_already_open(self):
        import msvcrt
        lock_path=self.root/'desktop.lock'
        with lock_path.open('w+b') as handle:
            handle.write(b'0');handle.flush();handle.seek(0)
            msvcrt.locking(handle.fileno(),msvcrt.LK_NBLCK,1)
            try:
                result=subprocess.run([sys.executable,str(app.ROOT/'desktop.py'),'--self-test'],
                    env={**os.environ,'LOCAL_CLIP_DATA':str(self.root.resolve())},capture_output=True,text=True,timeout=30)
            finally:
                handle.seek(0);msvcrt.locking(handle.fileno(),msvcrt.LK_UNLCK,1)
        self.assertNotEqual(result.returncode,0)
        self.assertIn('already open for this library',result.stderr)
