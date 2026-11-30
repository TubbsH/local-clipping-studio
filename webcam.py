"""Conservative local detection of a stable, inset webcam panel in a selected clip."""
import math
import subprocess
from pathlib import Path

import cv2
import numpy as np


def normalized_region(x, y, width, height):
    x, y = round(min(1.,max(0.,x)),5), round(min(1.,max(0.,y)),5)
    return dict(x=x, y=y, width=max(0.,min(round(width,5),round(1-x,5))),
                height=max(0.,min(round(height,5),round(1-y,5))))


def gameplay_region(camera):
    x,y,w,h=(camera[k] for k in ('x','y','width','height'))
    regions=[(0,0,x,1),(x+w,0,1-x-w,1),(0,0,1,y),(0,y+h,1,1-y-h)]
    choices=[r for r in regions if r[2]>=.25 and r[3]>=.25]
    if not choices:
        return dict(x=0.,y=0.,width=1.,height=1.)
    return normalized_region(*max(choices,key=lambda r:r[2]*r[3]))


def panel_for_face(image, face):
    height,width=image.shape[:2]
    x,y,w,h=face[:4]
    gray=cv2.cvtColor(image,cv2.COLOR_BGR2GRAY)
    edges=cv2.Canny(gray,60,150)
    edges=cv2.morphologyEx(edges,cv2.MORPH_CLOSE,np.ones((3,3),np.uint8))
    contours,_=cv2.findContours(edges,cv2.RETR_LIST,cv2.CHAIN_APPROX_SIMPLE)
    choices=[]
    for contour in contours:
        perimeter=cv2.arcLength(contour,True)
        polygon=cv2.approxPolyDP(contour,.025*perimeter,True)
        if len(polygon)!=4 or not cv2.isContourConvex(polygon):
            continue
        left,top,pw,ph=cv2.boundingRect(polygon)
        area=pw*ph/(width*height)
        if not .015<=area<=.32 or not .65<=pw/ph<=2.4:
            continue
        if not (left<=x and top<=y and left+pw>=x+w and top+ph>=y+h):
            continue
        if pw<w*1.35 or ph<h*1.3:
            continue
        # Real inset panels are near a source edge; central scene rectangles are ambiguous.
        if min(left/width,top/height,(width-left-pw)/width,(height-top-ph)/height)>.075:
            continue
        choices.append((area,(left/width,top/height,pw/width,ph/height)))
    return normalized_region(*min(choices,key=lambda c:c[0])[1]) if choices else None


def summarize(observations, sampled, width, height):
    empty=dict(detected=False,candidate=None,sampled_frames=sampled,method='local_face_and_inset_edges',
               message='No stable inset webcam was confidently detected. Your framing is unchanged; manual Gameplay regions are still available.')
    if width/height<1.15:
        return {**empty,'message':'This source is portrait or nearly square. It may already be composed; review it manually before adding a stacked webcam layout.'}
    tracks=[]
    for item in observations:
        cx,cy=item['center']
        matches=[t for t in tracks if abs(t['center'][0]-cx)<.075 and abs(t['center'][1]-cy)<.09]
        track=min(matches,key=lambda t:abs(t['center'][0]-cx)+abs(t['center'][1]-cy)) if matches else None
        if track is None:
            track=dict(center=(cx,cy),items=[]);tracks.append(track)
        if any(i['sample']==item['sample'] for i in track['items']):
            continue
        track['items'].append(item)
    candidates=[]
    for track in tracks:
        items=track['items'];coverage=len(items)/max(1,sampled)
        if coverage<.6:
            continue
        panels=[i['panel'] for i in items if i.get('panel')]
        faces=[i['face'] for i in items]
        cx,cy=track['center']
        # A stable face alone is not proof that a facecam overlay exists.
        if not (cx<.3 or cx>.7 or cy<.24 or cy>.76):
            continue
        supported=False
        if len(panels)>=max(3,math.ceil(sampled*.4)):
            boxes=np.asarray([[p[k] for k in ('x','y','width','height')] for p in panels])
            spread=float(np.max(np.median(np.abs(boxes-np.median(boxes,axis=0)),axis=0)))
            camera=normalized_region(*np.median(boxes,axis=0))
            supported=spread<.025
        else:
            f=np.median(np.asarray(faces),axis=0);fx,fy,fw,fh=f
            camera=normalized_region(fx-fw*1.2,fy-fh*.7,fw*3.4,fh*3.5)
        if camera['width']<.04 or camera['height']<.04 or camera['width']*camera['height']>.33:
            continue
        candidates.append((supported,coverage,dict(facecam=camera,gameplay=gameplay_region(camera))))
    if not candidates:
        return empty
    candidates.sort(key=lambda c:(c[0],c[1]),reverse=True)
    supported,coverage,regions=candidates[0]
    if len(candidates)>1 and candidates[1][0] and candidates[1][1]>=coverage-.1:
        supported=False
    return {**empty,'detected':bool(supported),'candidate':regions,'face_coverage':round(coverage,2),
        'message':('Webcam inset detected. Saved webcam-on-top / gameplay-below framing. Review the frame preview before exporting.' if supported else
                   'A camera-like face was found, but its panel boundaries are uncertain. Framing is unchanged. You can try the suggested split and adjust its regions.')}


def detect_webcam(source,start,end,ffmpeg,progress):
    if not all(math.isfinite(v) for v in (start,end)) or start<0 or not 0<end-start<=600:
        raise ValueError('Choose a clip up to ten minutes long for webcam detection')
    model=Path(__file__).resolve().parent/'assets/face_detection_yunet.onnx'
    if not model.is_file():
        raise RuntimeError('The bundled face detection model is missing. Reinstall the app.')
    cv2.setNumThreads(2)
    detector=cv2.FaceDetectorYN.create(str(model),'',(320,320),.7,.3,1000)
    observations=[];width=height=0;sampled=0
    for index,at in enumerate(np.linspace(start+.05*(end-start),end-.05*(end-start),9)):
        progress(f'Detecting webcam in selected clip: {index+1}/9 frames…')
        result=subprocess.run([ffmpeg,'-v','error','-ss',str(at),'-i',str(source),'-frames:v','1',
            '-vf','scale=960:-2','-f','image2pipe','-vcodec','mjpeg','pipe:1'],capture_output=True,
            timeout=40,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        if result.returncode or not result.stdout:
            raise RuntimeError('Could not inspect this clip. Existing framing was preserved.')
        image=cv2.imdecode(np.frombuffer(result.stdout,np.uint8),cv2.IMREAD_COLOR)
        if image is None:
            raise RuntimeError('Could not decode a webcam detection frame')
        height,width=image.shape[:2];sampled+=1
        detector.setInputSize((width,height));_,faces=detector.detect(image)
        for face in faces if faces is not None else []:
            x,y,w,h=map(float,face[:4]);cx,cy=(x+w/2)/width,(y+h/2)/height
            if w<=0 or h<=0 or w*h/(width*height)>.08:
                continue
            observations.append(dict(sample=index,center=(cx,cy),face=(x/width,y/height,w/width,h/height),
                                     panel=panel_for_face(image,face)))
    return {**summarize(observations,sampled,width,height),'start':start,'end':end}
