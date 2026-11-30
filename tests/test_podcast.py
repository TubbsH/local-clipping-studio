import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import app
from podcast import SpeakerSelector
from framing import framing_graph


class PodcastTests(unittest.TestCase):
    def test_empty_podcast_timeline_is_generated_before_rendering(self):
        with tempfile.TemporaryDirectory() as temp:
            folder=Path(temp);p={}
            options=app.Export(start=20,end=30,clip_id='4'*32,layout='podcast')
            result=dict(shots=[dict(at=20,x=.2),dict(at=25,x=.8)],faces=2)
            with patch('podcast.track_speakers',return_value=result) as tracker:
                app.ensure_podcast_camera(folder,p,options,lambda _:None)
                self.assertEqual(tracker.call_count,1)
                app.ensure_podcast_camera(folder,p,options,lambda _:None)
                self.assertEqual(tracker.call_count,1)
            self.assertEqual(len(options.speaker_shots),2)
            self.assertEqual(p['clip_edits']['4'*32]['speaker_shots'][1]['x'],.8)

    def test_old_static_podcast_preview_is_not_reused(self):
        with tempfile.TemporaryDirectory() as temp,patch.object(app,'DATA',Path(temp)):
            pid='5'*32;cid='6'*32;folder=Path(temp)/pid;folder.mkdir()
            options=app.Export(start=0,end=5,clip_id=cid,layout='podcast')
            p=dict(duration=10,clips=[dict(id=cid,start=0,end=5)],clip_previews={cid:dict(file='old.mp4',settings=options.model_dump())})
            p['clip_previews'][cid]['key']=app.preview_key(p,options)
            (folder/'old.mp4').write_bytes(b'old')
            app.save(folder,p)
            with patch('app.submit',return_value={'ok':True}) as submit:
                self.assertEqual(app.rendered_clip_preview(pid,options),{'ok':True})
                submit.assert_called_once()
            self.assertEqual(app.detail(pid)['clip_previews'],{})

    def test_speaker_changes_are_debounced_and_silence_does_not_switch(self):
        select=SpeakerSelector(hold=2)
        def faces(a,b):return [dict(x=.2,y=.2,mouth=a),dict(x=.8,y=.2,mouth=b)]
        self.assertEqual(select.update(0,faces(.3,0))[0],.2)
        self.assertEqual(select.update(.5,faces(0,.8))[0],.2)
        self.assertEqual(select.update(2,faces(0,0))[0],.2)
        self.assertEqual(select.update(2.4,faces(0,.8))[0],.8)
        self.assertIsNone(select.update(4,faces(.9,0),speech=False))
        self.assertEqual(select.current,1)

    def test_camera_timeline_validation(self):
        from pydantic import ValidationError
        for shots in [[dict(at=0,x=2)],[dict(at=2,x=.2),dict(at=1,x=.5)],[dict(at=1,x=.2),dict(at=1,x=.8)]]:
            with self.assertRaises(ValidationError):app.Framing(layout='podcast',speaker_shots=shots)

    def test_rendered_pan_and_source_time_offset(self):
        import av
        with tempfile.TemporaryDirectory() as temp:
            folder=Path(temp)
            result=subprocess.run([app.ffmpeg(),'-v','error','-y','-f','lavfi','-i',
                'color=red:s=640x360:d=2,drawbox=x=320:y=0:w=320:h=360:color=blue:t=fill',
                '-c:v','libx264',str(folder/'source.mp4')],capture_output=True)
            self.assertEqual(result.returncode,0)
            for at,channel in [(.3,0),(1.3,2)]:
                options=app.Export(start=at,end=at+.1,layout='podcast',captions=False,speaker_smooth=0,
                    speaker_shots=[app.SpeakerShot(at=0,x=.2),app.SpeakerShot(at=1,x=.8)])
                output=folder/f'{channel}.png'
                result=subprocess.run([app.ffmpeg(),'-v','error','-y','-ss',str(at),'-i',str(folder/'source.mp4'),
                    '-filter_complex',framing_graph(options,width=270,height=480),'-map','[out]',
                    '-frames:v','1','-threads','1',str(output)],capture_output=True)
                self.assertEqual(result.returncode,0,result.stderr)
                with av.open(str(output)) as source:frame=next(source.decode(video=0)).to_ndarray(format='rgb24')
                self.assertGreater(int(frame[240,135,channel]),200)

    def test_tracking_keeps_clip_settings_and_saves_camera_points(self):
        with tempfile.TemporaryDirectory() as temp,patch.object(app,'DATA',Path(temp)):
            pid='2'*32;cid='3'*32;folder=Path(temp)/pid;folder.mkdir()
            app.save(folder,dict(id=pid,clips=[dict(id=cid,start=10,end=15,title='Podcast')],words=[],segments=[]))
            options=app.TrackPodcast(clip_id=cid,start=10,end=15,title='Podcast',headline='Headline',layout='podcast')
            result=dict(shots=[dict(at=10,x=.2,speaker=0),dict(at=12,x=.8,speaker=1)],faces=2,method='test')
            with patch('podcast.track_speakers',return_value=result) as tracker:
                app.task(pid,'track-speakers',options)
                self.assertEqual(tracker.call_args.args[1:3],(10,15))
            saved=app.read(folder)['clip_edits'][cid]
            self.assertEqual(saved['headline'],'Headline')
            self.assertEqual(saved['speaker_shots'],[dict(at=10,x=.2),dict(at=12,x=.8)])
            self.assertEqual(app.Export(**saved).layout,'podcast')
            app.jobs.pop(pid,None)
