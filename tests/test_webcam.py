import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import cv2
import numpy as np
from fastapi.testclient import TestClient
import app
from webcam import summarize, gameplay_region, panel_for_face, normalized_region


class WebcamTests(unittest.TestCase):
    def observations(self,panel=True):
        return [dict(sample=i,center=(.12,.14),face=(.08,.08,.08,.12),
                     panel=dict(x=0,y=0,width=.26,height=.35) if panel else None) for i in range(9)]

    def test_stable_bordered_inset_is_applied_but_face_alone_is_not(self):
        result=summarize(self.observations(),9,1920,1080)
        self.assertTrue(result['detected'])
        self.assertEqual(result['candidate']['facecam']['width'],.26)
        weak=summarize(self.observations(False),9,1920,1080)
        self.assertFalse(weak['detected']);self.assertIsNotNone(weak['candidate'])

    def test_portrait_no_face_and_inconsistent_face_do_not_auto_stack(self):
        self.assertFalse(summarize(self.observations(),9,720,1280)['detected'])
        self.assertFalse(summarize([],9,1920,1080)['detected'])
        self.assertFalse(summarize(self.observations()[:2],9,1920,1080)['detected'])

    def test_gameplay_region_excludes_the_detected_webcam(self):
        for camera in [dict(x=0,y=0,width=.25,height=.3),dict(x=.75,y=.7,width=.25,height=.3)]:
            game=gameplay_region(camera)
            overlap=max(0,min(game['x']+game['width'],camera['x']+camera['width'])-max(game['x'],camera['x']))*max(0,min(game['y']+game['height'],camera['y']+camera['height'])-max(game['y'],camera['y']))
            self.assertAlmostEqual(overlap,0)
            self.assertGreater(game['width']*game['height'],.5)

    def test_panel_bounds_use_edges_not_just_face_expansion(self):
        image=np.zeros((720,1280,3),np.uint8)
        cv2.rectangle(image,(2,2),(330,245),(255,255,255),4)
        panel=panel_for_face(image,np.array([110,55,70,100]))
        self.assertIsNotNone(panel)
        self.assertAlmostEqual(panel['width'],330/1280,delta=.015)
        self.assertAlmostEqual(panel['height'],245/720,delta=.015)

    def test_no_rounding_overflow_at_source_edges(self):
        r=normalized_region(.777777,.666666,.222223,.333334)
        self.assertLessEqual(r['x']+r['width'],1.000001)
        self.assertLessEqual(r['y']+r['height'],1.000001)

    def test_job_preserves_captions_and_only_applies_a_confident_detection(self):
        with tempfile.TemporaryDirectory() as temp,patch.object(app,'DATA',Path(temp)),patch.object(app,'jobs',{}):
            pid='9'*32;cid='8'*32;folder=Path(temp)/pid;folder.mkdir()
            original=dict(id=pid,duration=20,clips=[dict(id=cid,start=5,end=10,title='Clip')],
                clip_edits={},word_edits={'word':'Correction'},words=[],segments=[],exports=['old.mp4'])
            options=app.Export(clip_id=cid,start=5,end=10,title='Keep title',headline='Keep headline')
            for detected in (False,True):
                app.save(folder,original)
                result={**summarize(self.observations(),9,1920,1080),'detected':detected,'start':5,'end':10}
                with patch('webcam.detect_webcam',return_value=result) as scan:
                    app.task(pid,'detect-webcam',options)
                    self.assertEqual(scan.call_args.args[1:3],(5,10))
                p=app.read(folder)
                self.assertEqual(p['word_edits'],{'word':'Correction'})
                self.assertEqual(p['exports'],['old.mp4'])
                self.assertEqual(p['clip_edits'].get(cid,{}).get('layout'), 'gameplay' if detected else None)
                if detected:self.assertEqual(p['clip_edits'][cid]['headline'],'Keep headline')

    def test_endpoint_rejects_unknown_clip_or_invalid_range(self):
        with tempfile.TemporaryDirectory() as temp,patch.object(app,'DATA',Path(temp)),patch.object(app,'jobs',{}):
            pid='7'*32;cid='6'*32;folder=Path(temp)/pid;folder.mkdir()
            app.save(folder,dict(id=pid,duration=20,clips=[dict(id=cid,start=0,end=10)]))
            with TestClient(app.app,base_url='http://127.0.0.1') as client,patch.object(app,'submit',return_value={'ok':True}) as queue:
                for data in [dict(start=0,end=10),dict(start=0,end=10,clip_id='5'*32),dict(start=0,end=601,clip_id=cid),dict(start=0,end=21,clip_id=cid)]:
                    self.assertEqual(client.post(f'/api/projects/{pid}/detect-webcam',json=data).status_code,400)
                self.assertEqual(client.post(f'/api/projects/{pid}/detect-webcam',json=dict(start=0,end=10,clip_id=cid)).status_code,200)
                self.assertEqual(queue.call_args.args[1],'detect-webcam')


if __name__=='__main__':unittest.main()
