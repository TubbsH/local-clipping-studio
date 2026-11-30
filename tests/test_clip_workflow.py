import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import app
from clip_scan import missing_ranges, pick_windows, scan_video


class ClipWorkflowTests(unittest.TestCase):
    def test_overlap_only_transcribes_missing_audio(self):
        self.assertEqual(missing_ranges(10, 50, [(0, 20), (30, 40), (18, 28)]), [(28, 30), (40, 50)])
        self.assertEqual(missing_ranges(10, 20, [(0, 30)]), [])

    def test_discovery_bounds_and_nonoverlap(self):
        clips = pick_windows([1]*240+[8]*60, 300, 20, 45)
        self.assertTrue(clips)
        for c in clips:
            self.assertGreaterEqual(c['start'], 0)
            self.assertLessEqual(c['end'], 300)
            self.assertLessEqual(c['end']-c['start'], 45)
            self.assertIsNone(c['score'])
        for i, a in enumerate(clips):
            for b in clips[i+1:]:
                self.assertLess(max(0, min(a['end'], b['end'])-max(a['start'], b['start'])), 9)
        self.assertEqual(len(pick_windows([], 3, 20, 60)), 1)

    def test_transcription_is_bounded_offset_and_cached(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            p = dict(words=[dict(id='old', start=2, end=3, text='Original')],
                     segments=[], word_edits={'old':'Corrected'}, transcription_scope='clips',
                     transcript_ranges=[dict(start=0, end=10)])
            word = SimpleNamespace(start=.2, end=.7, word=' clip')
            segment = SimpleNamespace(start=.1, end=1, text='clip', words=[word])
            model = SimpleNamespace(transcribe=lambda *a, **k: (iter([segment]), SimpleNamespace(language='en')))
            with patch('app.speech_model', return_value=model) as loader, patch('app.subprocess.run', return_value=SimpleNamespace(returncode=0)) as run:
                app.transcribe_range(folder, p, 5, 15, 'base', lambda _:None)
                command = run.call_args.args[0]
                self.assertEqual(command[command.index('-ss')+1], '10')
                self.assertEqual(float(command[command.index('-t')+1]), 5)
                self.assertEqual(p['words'][-1]['start'], 10.2)
                self.assertEqual(p['word_edits'], {'old':'Corrected'})
                app.transcribe_range(folder, p, 5, 15, 'base', lambda _:None)
                self.assertEqual(loader.call_count, 1)
                self.assertEqual(run.call_count, 1)
                self.assertFalse(list(folder.glob('speech-*.wav')))

    def test_legacy_transcript_is_not_replaced(self):
        p = dict(segments=[dict(start=0, end=20, text='Old transcript')])
        with patch('app.speech_model') as model:
            app.transcribe_range(Path('.'), p, 5, 15, 'base', lambda _:None)
            model.assert_not_called()

    def test_scan_keeps_saved_clips_without_loading_speech(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(app, 'DATA', Path(temp)):
            pid='a'*32; folder=Path(temp)/pid; folder.mkdir()
            app.save(folder, dict(id=pid, clips=[dict(id='b'*32, start=0, end=10, title='Saved')],
                 clip_edits={'b'*32:dict(title='Saved')}, words=[], word_edits={'old':'Correction'}))
            with patch('app.scan_video', return_value=([dict(start=20, end=40, title='New')], 60)), patch('app.speech_model') as model:
                app.task(pid, 'analyze', app.Analyze())
                model.assert_not_called()
            p=app.read(folder)
            self.assertEqual(len(p['clips']), 2)
            self.assertEqual(p['word_edits'], {'old':'Correction'})
            self.assertEqual(p['clips'][0]['id'], 'b'*32)
            app.jobs.pop(pid, None)

    def test_bounded_transcription_request(self):
        from pydantic import ValidationError
        for values in [dict(start=10,end=10), dict(start=0,end=601), dict(start=float('nan'),end=10)]:
            with self.assertRaises(ValidationError): app.ClipTranscription(**values)

    def test_real_scan_and_cached_portrait_thumbnail(self):
        import subprocess
        from PIL import Image
        with tempfile.TemporaryDirectory() as temp, patch.object(app, 'DATA', Path(temp)):
            pid='c'*32; cid='d'*32; folder=Path(temp)/pid; folder.mkdir()
            result = subprocess.run([app.ffmpeg(), '-v','error','-y','-f','lavfi','-i','testsrc2=s=320x180:r=10:d=6',
                '-f','lavfi','-i','sine=frequency=440:duration=6','-c:v','libx264','-c:a','aac',str(folder/'source.mp4')],capture_output=True)
            self.assertEqual(result.returncode, 0)
            clips, duration = scan_video(folder/'source.mp4', app.ffmpeg(), 5, 6, lambda _:None)
            self.assertTrue(clips); self.assertAlmostEqual(duration, 6, delta=.1)
            clips[0]['id']=cid
            app.save(folder, dict(id=pid, name='Fixture', clips=clips, words=[], segments=[]))
            response=app.clip_thumbnail(pid,cid)
            with Image.open(response.path) as im: self.assertEqual(im.size, (270,480))
            with patch('app.subprocess.run') as render:
                app.clip_thumbnail(pid,cid)
                render.assert_not_called()
            self.assertNotIn('words', app.projects()[0])

    def test_styled_preview_extracts_only_clip_audio_and_reuses_cache(self):
        import subprocess
        import wave
        import av
        with tempfile.TemporaryDirectory() as temp, patch.object(app, 'DATA', Path(temp)):
            pid='e'*32; cid='f'*32; folder=Path(temp)/pid; folder.mkdir()
            result=subprocess.run([app.ffmpeg(),'-v','error','-y','-f','lavfi','-i','color=blue:s=320x180:r=10:d=6',
                '-f','lavfi','-i','sine=frequency=440:duration=6','-c:v','libx264','-c:a','aac',str(folder/'source.mp4')],capture_output=True)
            self.assertEqual(result.returncode,0)
            app.save(folder,dict(id=pid,name='Preview',duration=6,words=[],segments=[],exports=[],
                clips=[dict(id=cid,start=1,end=3,title='A clip')]))
            def transcribe(path, **kwargs):
                with wave.open(path) as audio:
                    self.assertAlmostEqual(audio.getnframes()/audio.getframerate(),2,delta=.05)
                word=SimpleNamespace(start=.1,end=.7,word=' Captions')
                segment=SimpleNamespace(start=.1,end=.7,text='Captions',words=[word])
                return iter([segment]),SimpleNamespace(language='en')
            options=app.Export(start=1,end=3,clip_id=cid,title='A clip')
            with patch('app.speech_model',return_value=SimpleNamespace(transcribe=transcribe)):
                app.task(pid,'preview',options)
            self.assertEqual(app.jobs[pid]['status'],'done',app.jobs[pid])
            p=app.read(folder); record=p['clip_previews'][cid]
            self.assertEqual(p['exports'],[])
            self.assertAlmostEqual(p['words'][0]['start'],1.1)
            with av.open(str(folder/record['file'])) as video:
                self.assertEqual((video.streams.video[0].width,video.streams.video[0].height),(360,640))
                self.assertAlmostEqual(video.duration/av.time_base,2,delta=.2)
            with patch.object(app.pool,'submit') as queue:
                self.assertEqual(app.rendered_clip_preview(pid,options)['file'],record['file'])
                queue.assert_not_called()
            app.jobs.pop(pid,None)
