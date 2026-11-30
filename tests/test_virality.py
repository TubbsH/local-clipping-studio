import json
import math
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import app
import virality


class ViralityTests(unittest.TestCase):
    def test_published_coefficients_and_clamp(self):
        features=dict(hook_motion_intensity=68.5,scene_cut_rate=18,audio_rms_energy=.72,
                      transcript_wpm=165,text_overlay_ratio=.45,color_vibrancy=76.2,resolution_aspect=.5625)
        expected=-19.2225+68.5*.2198+18*.9494+.72*15.658+165*.0956+.45*12.5665+76.2*.1569+.5625*9.597
        self.assertEqual(virality.predict(features),round(expected,1))
        self.assertEqual(virality.predict({k:0 for k in features}),10)
        self.assertEqual(virality.predict({k:10000 for k in features}),98)
        with self.assertRaises(ValueError):virality.predict({**features,'transcript_wpm':math.nan})

    def test_unknown_overlay_stays_unknown_with_explicit_range(self):
        features=dict(hook_motion_intensity=40,scene_cut_rate=5,audio_rms_energy=.2,
                      transcript_wpm=160,text_overlay_ratio=None,color_vibrancy=50,resolution_aspect=16/9)
        with patch.object(virality,'extract_features',return_value=(features,{})):
            report=virality.score_clip(Path('unused'),{'start':10,'end':30},'',app.ffmpeg(),lambda _:None)
        self.assertIsNone(report['features']['text_overlay_ratio'])
        low,high=report['score_range']
        self.assertLess(low,report['score']);self.assertLess(report['score'],high)
        self.assertIn('Synthetic',report['notice'])

    def test_real_selected_range_audio_color_and_word_speed(self):
        with tempfile.TemporaryDirectory() as temp:
            source=Path(temp)/'source.mp4'
            subprocess.run([app.ffmpeg(),'-v','error','-y','-f','lavfi','-i','color=red:s=160x90:r=16:d=4',
                '-f','lavfi','-i','sine=frequency=440:duration=4','-c:v','libx264','-c:a','aac',str(source)],
                check=True,capture_output=True)
            values,measurement=virality.extract_features(source,1,3,'one two three four',app.ffmpeg(),lambda _:None)
            self.assertEqual(values['transcript_wpm'],120)
            self.assertEqual(values['scene_cut_rate'],0)
            self.assertGreater(values['audio_rms_energy'],0)
            self.assertGreater(values['color_vibrancy'],90)
            self.assertEqual(measurement['duration'],2)
            self.assertAlmostEqual(values['resolution_aspect'],16/9,places=4)
            self.assertLessEqual(measurement['sampled_frames'],17)
            with self.assertRaises(ValueError):virality.extract_features(source,0,181,'',app.ffmpeg(),lambda _:None)

    def test_silent_monochrome_clip_is_not_given_fake_audio_or_color(self):
        with tempfile.TemporaryDirectory() as temp:
            source=Path(temp)/'source.mp4'
            subprocess.run([app.ffmpeg(),'-v','error','-y','-f','lavfi','-i','color=gray:s=90x160:r=8:d=1',str(source)],check=True,capture_output=True)
            values,meta=virality.extract_features(source,0,1,'',app.ffmpeg(),lambda _:None)
            self.assertFalse(meta['has_audio'])
            self.assertEqual(values['audio_rms_energy'],0)
            self.assertEqual(values['transcript_wpm'],0)
            self.assertLess(values['color_vibrancy'],1)

    def test_repository_mode_needs_no_ollama_and_preserves_saves(self):
        with tempfile.TemporaryDirectory() as temp,patch.object(app,'DATA',Path(temp)),patch.object(app,'jobs',{}):
            pid='e'*32;folder=Path(temp)/pid;folder.mkdir()
            app.save(folder,dict(id=pid,clips=[dict(id='saved',start=0,end=5,title='Keep')],
                 clip_edits={'saved':{}},words=[],segments=[],word_edits={'w':'fixed'}))
            candidates=[dict(start=10,end=20,title='A'),dict(start=30,end=40,title='B')]
            with patch.object(app,'scan_video',return_value=(candidates,60)),patch.object(app,'transcribe_range'),patch.object(app,'check_model') as check,patch.object(app,'review_clip') as review,patch.object(app,'repository_score',side_effect=[{'score':25},{'score':75}]):
                app.task(pid,'analyze',app.Analyze(discovery='repo_virality'))
            check.assert_not_called();review.assert_not_called()
            p=app.read(folder)
            self.assertEqual([c['start'] for c in p['clips']],[0,30,10])
            self.assertEqual(p['word_edits'],{'w':'fixed'})
            self.assertEqual(p['clips'][1]['score'],75)
            self.assertEqual(app.jobs[pid]['status'],'done')

    def test_extraction_failure_does_not_replace_the_gallery(self):
        with tempfile.TemporaryDirectory() as temp,patch.object(app,'DATA',Path(temp)),patch.object(app,'jobs',{}):
            pid='f'*32;folder=Path(temp)/pid;folder.mkdir()
            old=[dict(id='existing',start=0,end=5,title='Keep')]
            app.save(folder,dict(id=pid,clips=old))
            with patch.object(app,'scan_video',return_value=([dict(start=0,end=5)],5)),patch.object(app,'transcribe_range'),patch.object(app,'repository_score',side_effect=ValueError('Cannot decode')),patch.object(app.logging,'exception'):
                app.task(pid,'analyze',app.Analyze(discovery='repo_virality'))
            self.assertEqual(app.read(folder)['clips'],old)
            self.assertEqual(app.jobs[pid]['status'],'error')


if __name__=='__main__':unittest.main()
