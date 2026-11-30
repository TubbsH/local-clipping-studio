"""Local adaptation of 123angmish/ai-virality-predictor's published linear model.

MIT attribution and pinned model metadata live in assets/virality_predictor.
The upstream model is trained on synthetic data, not real audience outcomes.
"""
import json
import math
import re
import subprocess
from functools import lru_cache
from pathlib import Path

import av
import cv2
import numpy as np

ASSETS = Path(__file__).resolve().parent/'assets'/'virality_predictor'


@lru_cache(maxsize=1)
def model_metadata():
    return json.loads((ASSETS/'model_metadata.json').read_text(encoding='utf-8'))


def predict(features):
    """Use the published rounded coefficients and upstream 10..98 score clamp."""
    meta = model_metadata()
    values = [float(features[key]) for key in meta['feature_columns']]
    if not all(math.isfinite(v) for v in values):
        raise ValueError('Virality inputs must be finite measurements')
    raw = meta['intercept']+sum(meta['coefficients'][key]*value
                               for key, value in zip(meta['feature_columns'], values))
    return round(min(98, max(10, raw)), 1)


def extract_features(source, start, end, transcript, ffmpeg, progress):
    if not all(math.isfinite(v) for v in (start, end)) or not 0 < end-start <= 180:
        raise ValueError('Benchmark analysis requires a clip of 0–180 seconds')
    with av.open(str(source)) as media:
        if not media.streams.video:
            raise ValueError('No video stream available for benchmark analysis')
        stream = media.streams.video[0]
        width, height = stream.codec_context.width, stream.codec_context.height
        has_audio = bool(media.streams.audio)
    if width <= 0 or height <= 0:
        raise ValueError('Could not measure source video dimensions')
    duration = end-start
    # Downsample the selected range only. At most ~111 MB for a 180s square clip.
    scale = 160/max(width, height)
    w, h = max(2, int(width*scale)//2*2), max(2, int(height*scale)//2*2)
    common = [ffmpeg, '-v', 'error', '-threads', '2', '-filter_threads', '1',
              '-ss', str(start), '-noautorotate', '-i', str(source), '-t', str(duration)]
    progress('Measuring clip motion, cuts and color locally…')
    result = subprocess.run(common+['-an', '-vf', f'fps=8,scale={w}:{h}', '-pix_fmt', 'bgr24',
        '-f', 'rawvideo', 'pipe:1'], capture_output=True, timeout=120,
        creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    size = w*h*3
    if result.returncode or len(result.stdout) < size:
        raise ValueError('Could not decode video for the benchmark. Existing clips are preserved.')
    count = len(result.stdout)//size
    frames = np.frombuffer(result.stdout[:count*size], np.uint8).reshape(count, h, w, 3)
    previous = None
    differences, saturation = [], []
    for frame in frames:
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        if previous is not None:
            differences.append(float(cv2.absdiff(gray, previous).mean()))
        previous = gray
        saturation.append(float(cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)[:, :, 1].mean()))
    hook = differences[:min(23, len(differences))]
    rms = 0.
    if has_audio:
        progress('Measuring clip audio energy locally…')
        audio = subprocess.run(common+['-map', '0:a:0', '-vn', '-ac', '1', '-ar', '8000',
            '-f', 's16le', 'pipe:1'], capture_output=True, timeout=120,
            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        if audio.returncode:
            raise ValueError('Could not measure clip audio. Existing clips are preserved.')
        samples = np.frombuffer(audio.stdout[:len(audio.stdout)//2*2], '<i2').astype(np.float32)/32768
        rms = float(np.sqrt(np.mean(samples*samples))) if samples.size else 0.
    return {
        'hook_motion_intensity': round(min(98, max(15, float(np.mean(hook))*5 if hook else 0)), 3),
        'scene_cut_rate': round(min(45, sum(d > 35 for d in differences)/duration*60), 3),
        'audio_rms_energy': round(rms, 5),
        'transcript_wpm': round(len(re.findall(r"\b\w+(?:['’-]\w+)*\b", transcript))/duration*60, 2),
        'text_overlay_ratio': None,
        'color_vibrancy': round(float(np.mean(saturation))/255*100, 3),
        'resolution_aspect': round(width/height, 5),
    }, {'duration': round(duration, 3), 'sampled_frames': count, 'sample_fps': 8,
        'sample_width': w, 'sample_height': h, 'has_audio': has_audio, 'source_aspect': f'{width}×{height}'}


def score_clip(source, clip, transcript, ffmpeg, progress):
    features, measurements = extract_features(source, clip['start'], clip['end'], transcript, ffmpeg, progress)
    # OCR is unavailable: do not present a fabricated caption measurement as fact.
    low = predict({**features, 'text_overlay_ratio': 0.})
    high = predict({**features, 'text_overlay_ratio': .8})
    score = predict({**features, 'text_overlay_ratio': .4})
    ranges = {'hook_motion_intensity': (10, 95), 'scene_cut_rate': (2, 30),
              'audio_rms_energy': (.1, .95), 'transcript_wpm': (110, 240),
              'color_vibrancy': (20, 98), 'resolution_aspect': (.5625, 1.777)}
    out_of_range = [key for key, (lo, hi) in ranges.items() if not lo <= features[key] <= hi]
    return {'score': score, 'score_range': [low, high], 'features': features,
            'measurements': measurements, 'out_of_training_range': out_of_range,
            'assumptions': ['Text overlay was not measured. Score uses 0.4; range varies it from 0 to 0.8.',
                            'Frames are sampled at 8 fps. Cut rate is an estimate; fast gameplay motion can resemble cuts.',
                            'Format is measured from the source clip, before crop, captions or export.'],
            'model': 'Published LinearRegression coefficients (rounded to four decimals)',
            'dataset': model_metadata()['dataset_source'],
            'repository': 'https://github.com/123angmish/ai-virality-predictor',
            'commit': '89a56f10895fddce7cb2d4da8159e28ec300d6ad',
            'notice': 'Synthetic benchmark score, not a measured probability of virality. Range reflects only unknown text coverage, not predictive confidence.'}
