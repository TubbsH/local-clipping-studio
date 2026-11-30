import unittest
from app import Analyze, Export, captions, stamp, suggest
from pydantic import ValidationError

class PipelineTests(unittest.TestCase):
    def test_candidates_fit_bounds_and_do_not_repeat(self):
        segments = [dict(start=i*5, end=(i+1)*5, text='Why this mistake matters. Learn how to fix it.') for i in range(40)]
        clips = suggest(segments, 20, 40)
        self.assertTrue(clips)
        for c in clips:
            self.assertTrue(20 <= c['end']-c['start'] <= 40)
        for i, a in enumerate(clips):
            for b in clips[i+1:]:
                overlap = max(0, min(a['end'],b['end'])-max(a['start'],b['start']))
                self.assertLess(overlap, .3*min(a['end']-a['start'],b['end']-b['start']))

    def test_captions_trim_and_escape(self):
        result = captions([dict(start=8,end=14,text='{hello}\\world'),dict(start=30,end=32,text='outside')],10,12)
        self.assertIn('0:00:00.00,0:00:02.00',result)
        self.assertIn('helloworld',result)
        self.assertNotIn('outside',result)

    def test_timestamp_carry(self):
        self.assertEqual(stamp(59.999),'0:01:00.00')

    def test_invalid_options(self):
        for options in [dict(start=float('nan'),end=30),dict(start=-1,end=3)]:
            with self.assertRaises(ValidationError): Export(**options)
        with self.assertRaises(ValidationError): Analyze(model='arbitrary')

if __name__ == '__main__': unittest.main()

class TranscriptionTests(unittest.TestCase):
    def test_cached_model_does_not_request_network(self):
        from unittest.mock import patch
        import app
        with patch('faster_whisper.WhisperModel') as model:
            app.load_speech_model('base', lambda message: None)
            self.assertEqual(model.call_count, 1)
            self.assertTrue(model.call_args.kwargs['local_files_only'])

    def test_audio_decoder_accepts_whisper_options(self):
        import tempfile
        import wave
        from faster_whisper.audio import decode_audio
        with tempfile.TemporaryDirectory() as folder:
            from pathlib import Path
            path = Path(folder) / 'test.wav'
            with wave.open(str(path), 'wb') as audio:
                audio.setnchannels(1)
                audio.setsampwidth(2)
                audio.setframerate(16000)
                audio.writeframes(b'\x00\x00' * 16000)
            self.assertEqual(len(decode_audio(str(path))), 16000)

class WordCaptionTests(unittest.TestCase):
    def test_phrases_break_at_pauses_and_trim_to_clip(self):
        from app import caption_phrases
        words=[dict(id='a',start=0,end=1,text='one'),dict(id='b',start=3,end=4,text='two')]
        phrases=caption_phrases(words,.5,3.5,{'a':'corrected'})
        self.assertEqual(len(phrases),2)
        self.assertEqual(phrases[0][0]['start'],.5)
        self.assertEqual(phrases[1][0]['end'],3.5)
        self.assertEqual(phrases[0][0]['text'],'corrected')
        self.assertEqual(words[0]['text'],'one')

    def test_karaoke_uses_corrected_text_and_preserves_pauses(self):
        from app import word_captions
        p={'words':[dict(id='a',start=10,end=11,text='hello'),dict(id='b',start=11.2,end=12,text='world')],'word_edits':{'a':'Hi'}}
        result=word_captions(p,10,12,'karaoke')
        self.assertIn(r'{\c&H0061F4B8&}Hi',result)
        self.assertIn('0:00:01.00,0:00:01.20',result)
        self.assertNotIn('hello',result)
        self.assertNotIn(r'{\c',word_captions(p,10,12,'phrase'))

    def test_saved_edits_preserve_original_and_reject_unknown_ids(self):
        from unittest.mock import patch
        from pathlib import Path
        import tempfile
        import app
        from fastapi import HTTPException
        with tempfile.TemporaryDirectory() as temp, patch.object(app,'DATA',Path(temp)):
            pid='b'*32
            folder=Path(temp)/pid
            folder.mkdir()
            app.save(folder,{'words':[dict(id='w0',start=0,end=1,text='original')]})
            app.edit_words(pid,app.WordEdits(edits={'w0':'corrected'}))
            saved=app.read(folder)
            self.assertEqual(saved['words'][0]['text'],'original')
            self.assertEqual(saved['word_edits'],{'w0':'corrected'})
            with self.assertRaises(HTTPException):
                app.edit_words(pid,app.WordEdits(edits={'missing':'oops'}))
            self.assertEqual(app.read(folder),saved)
            with self.assertRaises(HTTPException):
                app.analyze(pid,app.Analyze())

class FramingTests(unittest.TestCase):
    def test_regions_reject_out_of_bounds(self):
        from app import Region, Export
        from pydantic import ValidationError
        for kwargs in [dict(x=.9,width=.2),dict(y=.9,height=.2),dict(width=0),dict(x=float('nan'))]:
            with self.assertRaises(ValidationError): Region(**kwargs)
        with self.assertRaises(ValidationError): Export(start=0,end=1,focus_x=2)

    def test_actual_layout_geometry(self):
        import tempfile, subprocess
        from pathlib import Path
        import av
        from app import ffmpeg, Export, Region
        from framing import framing_graph
        with tempfile.TemporaryDirectory() as temp:
            folder=Path(temp)
            subprocess.run([ffmpeg(),'-y','-f','lavfi','-i','color=red:s=640x360:d=0.1,drawbox=x=320:y=0:w=320:h=360:color=blue:t=fill','-c:v','libx264','source.mp4'],cwd=folder,check=True,capture_output=True)
            cases=[('left',Export(start=0,end=1,focus_x=0)),('right',Export(start=0,end=1,focus_x=1)),('fit',Export(start=0,end=1,layout='fit')),('gameplay',Export(start=0,end=1,layout='gameplay',facecam=Region(width=.5),gameplay=Region(x=.5,width=.5)))]
            for name,options in cases:
                output=folder/(name+'.png')
                result=subprocess.run([ffmpeg(),'-y','-i','source.mp4','-filter_complex',framing_graph(options),'-map','[out]','-frames:v','1','-threads','1',output.name],cwd=folder,capture_output=True,text=True)
                self.assertEqual(result.returncode,0,result.stderr[-1500:])
                with av.open(str(output)) as container:
                    frame=next(container.decode(video=0)).to_ndarray(format='rgb24')
                self.assertEqual(frame.shape[:2],(1920,1080))
                if name=='left': self.assertGreater(int(frame[960,540,0]),200)
                if name=='right': self.assertGreater(int(frame[960,540,2]),200)
                if name=='gameplay':
                    self.assertGreater(int(frame[320,540,0]),200)
                    self.assertGreater(int(frame[1280,540,2]),200)

class SavedClipTests(unittest.TestCase):
    def test_clip_edits_are_independent_of_suggestions(self):
        import tempfile
        from pathlib import Path
        from unittest.mock import patch
        import app
        with tempfile.TemporaryDirectory() as temp, patch.object(app,'DATA',Path(temp)):
            pid='d'*32;folder=Path(temp)/pid;folder.mkdir()
            app.save(folder,{'clips':[dict(start=0,end=10,title='Original',score=60,text='source')],'exports':[]})
            cid=app.read(folder)['clips'][0]['id']
            result=app.save_clip(pid,app.ClipEdit(clip_id=cid,start=1,end=8,title='Edited',layout='fit',headline='A new headline'))
            saved=app.read(folder)
            self.assertEqual(saved['clips'][0]['title'],'Original')
            self.assertEqual(saved['clips'][0]['start'],0)
            self.assertEqual(saved['clip_edits'][cid]['start'],1)
            self.assertEqual(saved['clip_edits'][cid]['layout'],'fit')
            custom=app.save_clip(pid,app.ClipEdit(start=2,end=7,title='Custom'))['clip_id']
            self.assertNotEqual(custom,cid)
            self.assertEqual(len(app.read(folder)['clips']),2)
            from fastapi import HTTPException
            with self.assertRaises(HTTPException): app.analyze(pid,app.Analyze())

    def test_headline_has_own_layer_and_clip_relative_duration(self):
        from app import Export, export_subtitles
        result=export_subtitles({},Export(start=20,end=22,captions=False,headline=r'{Headline}\test'))
        self.assertIn('Style: Headline,',result)
        self.assertIn('Dialogue: 1,0:00:00.00,0:00:02.00,Headline',result)
        self.assertNotIn('{Headline}',result)
        self.assertNotIn('Dialogue: 0,',result)
        self.assertIn('0:00:05.00,Headline',export_subtitles({},Export(start=0,end=10,headline='Hello')))

    def test_invalid_saved_clips(self):
        from app import ClipEdit
        from pydantic import ValidationError
        for kwargs in [dict(start=5,end=2,title='Bad'),dict(start=0,end=601,title='Long'),dict(start=0,end=10,title=''),dict(start=0,end=10,title='Original',layout='original',captions=False,headline='Not vertical')]:
            with self.assertRaises(ValidationError): ClipEdit(**kwargs)

class LinkImportTests(unittest.TestCase):
    def test_supported_urls_are_canonicalized(self):
        from video_import import canonical_video_url
        pairs={
            'https://youtu.be/jNQXAC9IVRw?t=2':'https://www.youtube.com/watch?v=jNQXAC9IVRw',
            'https://m.youtube.com/shorts/jNQXAC9IVRw':'https://www.youtube.com/watch?v=jNQXAC9IVRw',
            'https://www.youtube.com/watch?v=jNQXAC9IVRw&list=abc':'https://www.youtube.com/watch?v=jNQXAC9IVRw',
            'https://www.twitch.tv/videos/123456?t=0h1m':'https://www.twitch.tv/videos/123456',
            'https://clips.twitch.tv/FaintLightGullWholeWheat':'https://clips.twitch.tv/FaintLightGullWholeWheat',
            'https://www.twitch.tv/name/clip/Some-Slug':'https://www.twitch.tv/name/clip/Some-Slug'}
        for value,expected in pairs.items(): self.assertEqual(canonical_video_url(value),expected)

    def test_invalid_links_are_rejected(self):
        from app import LinkImport
        from pydantic import ValidationError
        for url in ['file:///C:/test.mp4','http://127.0.0.1/a','https://youtube.com.evil.test/watch?v=jNQXAC9IVRw','https://user:pass@youtube.com/watch?v=jNQXAC9IVRw','https://www.youtube.com/playlist?list=abc','https://twitch.tv/somechannel','https://www.youtube.com:444/watch?v=jNQXAC9IVRw']:
            with self.assertRaises(ValidationError): LinkImport(url=url)
        with self.assertRaises(ValidationError): LinkImport(url='https://youtu.be/jNQXAC9IVRw',quality=999)

    def test_live_broadcasts_are_rejected(self):
        from video_import import reject_live
        self.assertIsNotNone(reject_live({'is_live':True}))
        self.assertIsNotNone(reject_live({'live_status':'is_upcoming'}))
        self.assertIsNone(reject_live({'live_status':'was_live'}))

    def test_import_state_and_retry_after_failure(self):
        import tempfile
        from pathlib import Path
        from unittest.mock import patch
        import app
        with tempfile.TemporaryDirectory() as temp, patch.object(app,'DATA',Path(temp)):
            pid='a'*32;folder=Path(temp)/pid;folder.mkdir()
            initial=dict(id=pid,name='Link',source_url='https://youtu.be/jNQXAC9IVRw',import_quality=720,source_ready=False,import_status='queued',clips=[],segments=[],exports=[])
            app.save(folder,initial)
            with patch('app.download_video',side_effect=ValueError('Unavailable')), patch('app.logging.exception'):
                app.import_task(pid)
            self.assertEqual(app.read(folder)['import_status'],'error')
            self.assertFalse(app.read(folder)['source_ready'])
            def downloaded(url,path,quality,progress,ffmpeg):
                (path/'source.mp4').write_bytes(b'test media')
                return {'name':'Downloaded title'}
            with patch('app.download_video',side_effect=downloaded): app.import_task(pid)
            saved=app.read(folder)
            self.assertEqual(saved['import_status'],'done')
            self.assertTrue(saved['source_ready'])
            self.assertEqual(saved['name'],'Downloaded title')
            app.jobs.pop(pid,None)

class CaptionDesignTests(unittest.TestCase):
    def test_real_font_width_changes_grouping(self):
        from app import caption_phrases
        from caption_design import CaptionTheme,text_width
        theme=CaptionTheme(font_size=64,max_width=400)
        self.assertGreater(text_width('WWW',theme),text_width('iii',theme))
        def words(text):return [dict(id=str(i),text=text,start=i*.2,end=i*.2+.15) for i in range(8)]
        wide=caption_phrases(words('WWW'),0,3,theme=theme)
        narrow=caption_phrases(words('iii'),0,3,theme=theme)
        self.assertGreater(len(wide),len(narrow))
        for phrase in wide+narrow:
            self.assertLessEqual(text_width(' '.join(w['text'] for w in phrase),theme),400)

    def test_two_line_layout_has_explicit_line_break(self):
        from app import caption_phrases,word_captions
        from caption_design import CaptionTheme
        theme=CaptionTheme(font_size=64,max_width=400,lines=2,background=True,color='#ff0000',highlight='#00ff00',outline=6)
        words=[dict(id=str(i),text='WWW',start=i*.2,end=i*.2+.15) for i in range(6)]
        groups=caption_phrases(words,0,2,theme=theme)
        self.assertTrue(any(w.get('line_break') for p in groups for w in p))
        result=word_captions({'words':words},0,2,'karaoke',theme)
        self.assertIn(r'\N',result)
        self.assertIn('Dialogue: -1,',result)
        self.assertIn(r'{\c&H0000FF00&}',result)
        self.assertIn('Style: Default,Arial,64,&H000000FF&',result)

    def test_theme_rejects_invalid_render_values(self):
        from caption_design import CaptionTheme
        from pydantic import ValidationError
        for value in [dict(font='Anything,Arial'),dict(color='red'),dict(font_size=10000),dict(max_width=0),dict(background_opacity=101)]:
            with self.assertRaises(ValidationError):CaptionTheme(**value)

    def test_saved_clip_keeps_caption_design(self):
        import tempfile
        from pathlib import Path
        from unittest.mock import patch
        import app
        from caption_design import CaptionTheme
        with tempfile.TemporaryDirectory() as temp, patch.object(app,'DATA',Path(temp)):
            folder=Path(temp)/('c'*32);folder.mkdir();app.save(folder,{'clips':[]})
            result=app.save_clip(folder.name,app.ClipEdit(start=0,end=2,title='Design',caption_theme=CaptionTheme(font='Georgia',color='#abcdef',lines=2)))
            theme=app.read(folder)['clip_edits'][result['clip_id']]['caption_theme']
            self.assertEqual(theme['font'],'Georgia');self.assertEqual(theme['color'],'#abcdef');self.assertEqual(theme['lines'],2)

class CaptionPreviewTimingTests(unittest.TestCase):
    def test_preview_does_not_restart_headline_at_later_timestamp(self):
        import tempfile,subprocess
        from pathlib import Path
        from unittest.mock import patch
        import av
        import app
        with tempfile.TemporaryDirectory() as temp, patch.object(app,'DATA',Path(temp)):
            folder=Path(temp)/('d'*32);folder.mkdir()
            r=subprocess.run([app.ffmpeg(),'-y','-f','lavfi','-i','color=blue:s=640x360:d=7','-c:v','libx264',str(folder/'source.mp4')],capture_output=True)
            self.assertEqual(r.returncode,0)
            app.save(folder,{'words':[]})
            counts=[]
            for at in [.5,6]:
                response=app.caption_preview(folder.name,app.CaptionPreview(start=0,end=7,at=at,captions=False,headline='Opening headline'))
                with av.open(str(response.path)) as container:
                    frame=next(container.decode(video=0)).to_ndarray(format='rgb24')
                region=frame[100:500]
                counts.append(int(((region[:,:,0]>200)&(region[:,:,1]>200)&(region[:,:,2]>200)).sum()))
            self.assertGreater(counts[0],50)
            self.assertEqual(counts[1],0)
