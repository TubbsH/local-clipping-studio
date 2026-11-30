"""Local visual active-speaker estimation; no identity recognition or cloud calls."""
import math
import subprocess
from pathlib import Path

import numpy as np


def model_path():
    return Path(__file__).resolve().parent/'assets/face_landmarker.task'


def create_landmarker(max_faces=4):
    import mediapipe as mp
    from mediapipe.tasks.python import vision
    if not model_path().is_file():
        raise RuntimeError('Podcast face model is missing. Rebuild the desktop app with its assets folder.')
    return vision.FaceLandmarker.create_from_options(vision.FaceLandmarkerOptions(
        base_options=mp.tasks.BaseOptions(model_asset_path=str(model_path())),
        running_mode=vision.RunningMode.IMAGE, num_faces=max_faces,
        min_face_detection_confidence=.35, min_face_presence_confidence=.35,
        min_tracking_confidence=.4))


class SpeakerSelector:
    """Track spatially nearby faces, debounce speaker changes, and hold during pauses."""
    def __init__(self, hold=2):
        self.hold = hold
        self.tracks = {}
        self.current = None
        self.last_switch = -100
        self.challenger = None
        self.votes = 0

    def update(self, time, faces, speech=True):
        self.tracks={i:t for i,t in self.tracks.items() if time-t['seen']<3}
        seen = {}
        for face in faces:
            candidates = [(abs(t['x']-face['x'])+abs(t['y']-face['y']), i)
                          for i,t in self.tracks.items() if i not in seen and time-t['seen']<2]
            distance, identity = min(candidates, default=(1, None))
            old = self.tracks.get(identity) if distance < .2 else None
            if old is None:
                identity = max([*self.tracks,*seen], default=-1)+1
            motion = abs(face['mouth']-old['mouth']) if old and face['mouth'] is not None and old['mouth'] is not None else 0
            local_motion=0
            if old and 'patch' in face and 'patch' in old:
                mouth_delta=float(np.mean(np.abs(face['patch']-old['patch'])))/255
                cheek_delta=float(np.mean(np.abs(face['cheek']-old['cheek'])))/255
                local_motion=max(0,mouth_delta-cheek_delta*.7)
            score = .55*(old['score'] if old else 0)+.45*(motion*4+local_motion*2+(face['mouth'] or 0)*.1)
            seen[identity] = dict(**face, seen=time, score=score)
        self.tracks.update(seen)
        if not seen or not speech:
            self.challenger=None; self.votes=0
            return None
        winner = max(seen, key=lambda i:seen[i]['score'])
        if self.current not in seen and (self.current is None or time-self.last_switch>=self.hold):
            self.current=winner;self.last_switch=time
        elif winner!=self.current and time-self.last_switch>=self.hold:
            current_score=seen.get(self.current, {}).get('score', 0)
            if seen[winner]['score']>current_score*1.35+.01:
                self.votes = self.votes+1 if self.challenger==winner else 1
                self.challenger=winner
                if self.votes>=2:
                    self.current=winner;self.last_switch=time;self.votes=0
            else:
                self.challenger=None;self.votes=0
        else:
            self.challenger=None;self.votes=0
        chosen=seen.get(self.current)
        return (chosen['x'], self.current) if chosen else None


def track_speakers(source, start, end, hold, max_faces, ffmpeg, progress):
    import av
    import cv2
    import mediapipe as mp
    from faster_whisper.vad import get_speech_timestamps, VadOptions
    progress('Detecting speech inside the selected clip…')
    audio=subprocess.run([ffmpeg,'-v','error','-ss',str(start),'-i',str(source),'-t',str(end-start),
        '-vn','-ac','1','-ar','16000','-f','f32le','pipe:1'],capture_output=True,
        creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0),timeout=120)
    if audio.returncode:
        raise RuntimeError('Podcast tracking needs an audible speech track. You can still add camera points manually.')
    speech=get_speech_timestamps(np.frombuffer(audio.stdout,dtype='<f4'),VadOptions(min_silence_duration_ms=350))
    intervals=[(start+s['start']/16000,start+s['end']/16000) for s in speech]
    selector=SpeakerSelector(hold)
    shots=[]; peak=0; sampled=0; next_time=start; visible=0
    cv2.setNumThreads(2)
    detector=cv2.FaceDetectorYN.create(str(model_path().parent/'face_detection_yunet.onnx'),'',(320,320),.6,.3,5000)
    with create_landmarker(1) as landmarker, av.open(str(source)) as video:
        stream=video.streams.video[0]
        stream.thread_type='AUTO';stream.codec_context.thread_count=2
        video.seek(max(0,int(start/stream.time_base)),stream=stream,backward=True)
        for frame in video.decode(stream):
            at=frame.time
            if at is None or at<next_time-.02:
                continue
            if at>=end:
                break
            next_time=at+1/3
            w=min(960,frame.width);h=max(2,round(frame.height*w/frame.width))
            array=frame.reformat(width=w,height=h,format='rgb24').to_ndarray()
            detector.setInputSize((w,h))
            _,boxes=detector.detect(np.ascontiguousarray(array[:,:,::-1]))
            faces=[]
            gray=cv2.cvtColor(array,cv2.COLOR_RGB2GRAY)
            for box in sorted(boxes if boxes is not None else [],key=lambda b:-b[-1])[:max_faces]:
                x,y,fw,fh=map(float,box[:4])
                left,top=max(0,int(x-fw*.35)),max(0,int(y-fh*.3))
                right,bottom=min(w,int(x+fw*1.35)),min(h,int(y+fh*1.3))
                if right<=left or bottom<=top:
                    continue
                tile=np.ascontiguousarray(array[top:bottom,left:right])
                result=landmarker.detect(mp.Image(image_format=mp.ImageFormat.SRGB,data=tile))
                mouth=None
                if result.face_landmarks:
                    points=result.face_landmarks[0];tw,th=right-left,bottom-top
                    width=math.hypot((points[61].x-points[291].x)*tw,(points[61].y-points[291].y)*th)
                    opening=math.hypot((points[13].x-points[14].x)*tw,(points[13].y-points[14].y)*th)
                    mouth=min(1,opening/max(1,width))
                def patch(cx,cy,pw,ph):
                    a,b=max(0,int(cx-pw/2)),max(0,int(cy-ph/2))
                    c,d=min(w,max(a+1,int(cx+pw/2))),min(h,max(b+1,int(cy+ph/2)))
                    return cv2.resize(gray[b:d,a:c],(24,12)).astype(np.float32)
                mx,my=(float(box[10]+box[12])/2,float(box[11]+box[13])/2)
                faces.append(dict(x=max(0,min(1,(x+fw/2)/w)),y=max(0,min(1,(y+fh/2)/h)),mouth=mouth,
                    patch=patch(mx,my,fw*.65,fh*.35),cheek=patch(x+fw/2,y+fh*.35,fw*.65,fh*.25)))
            peak=max(peak,len(faces));sampled+=1;visible+=bool(faces)
            selected=selector.update(at,faces,any(a<=at<=b for a,b in intervals))
            if selected:
                x,identity=selected
                if not shots or (at-shots[-1]['at']>=1 and (identity!=shots[-1]['speaker'] or abs(x-shots[-1]['x'])>.045)):
                    shots.append(dict(at=round(start if not shots else at,3),x=round(max(0,min(1,x)),4),speaker=identity))
            if sampled%15==0:
                progress(f'Following podcast faces: {min(100,int((at-start)/(end-start)*100))}%')
    if not shots:
        raise RuntimeError('Could not find a visible speaking face in this clip. Use camera points manually, or try a closer, front-facing shot.')
    return dict(shots=shots,faces=peak,sampled_frames=sampled,
                face_coverage=round(visible/max(1,sampled),2),method='speech_gated_mouth_motion')
