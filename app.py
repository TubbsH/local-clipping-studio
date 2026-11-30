"""Local Clipping Studio — all video processing stays on this machine."""
import json
import logging
import os
import re
import shutil
import stat
import subprocess
import threading
import uuid
import textwrap
import hashlib
import math
import html
import time
from datetime import datetime, timezone
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, UploadFile, Request
from fastapi.responses import FileResponse, HTMLResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, model_validator
from framing import framing_graph
from video_import import canonical_video_url, download_video
from caption_design import CaptionTheme, text_width, style_lines, ass_color, font_path
from clip_scan import scan_video, duration_of, missing_ranges
from publishing import Publishing, PublishPlan, router as publishing_router
from media_prepare import prepare_video
from highlight_ai import check_model, review_clip
from clip_finder import find_clips
from virality import score_clip as repository_score
from local_security import LocalOnlyMiddleware
from studio import router as studio_router
from product import VERSION
from media_runtime import ffmpeg_binary, video_encoder_args

ROOT = Path(__file__).resolve().parent
DATA = Path(os.environ.get('LOCAL_CLIP_DATA', str(ROOT / 'data'))).resolve()
DATA.mkdir(exist_ok=True)
app = FastAPI(title='Local Clipping Studio', version=VERSION)
app.add_middleware(LocalOnlyMiddleware)
app.include_router(studio_router)
app.mount('/static', StaticFiles(directory=ROOT / 'static'), name='static')
pool = ThreadPoolExecutor(max_workers=1)
lock = threading.Lock()
jobs = {}
_model_cache = {}
thumbnail_slots = threading.Semaphore(2)


def load_speech_model(name, progress):
    from faster_whisper import WhisperModel
    from huggingface_hub.errors import LocalEntryNotFoundError
    kwargs = dict(device='cpu', compute_type='int8', cpu_threads=max(2, min(8, (os.cpu_count() or 4) - 2)),
                  num_workers=1, download_root=str(DATA / 'models'))
    progress('Loading cached speech model…')
    local = DATA / 'models-local' / name
    if (local / 'model.bin').is_file():
        return WhisperModel(str(local), local_files_only=True, **kwargs)
    try:
        return WhisperModel(name, local_files_only=True, **kwargs)
    except LocalEntryNotFoundError:
        progress(f'Downloading {name} speech model for first use…')
    try:
        return WhisperModel(name, **kwargs)
    except Exception as exc:
        raise RuntimeError(
            f'Could not download the {name} speech model. Connect to the internet and '
            'run .\\download-model.ps1, then retry Find clips. '
            'Your video has not been uploaded.'
        ) from exc


def speech_model(name, progress):
    # Jobs share one worker; retain one model instead of reloading for every short clip.
    if name not in _model_cache:
        _model_cache.clear()
        _model_cache[name] = load_speech_model(name, progress)
    return _model_cache[name]


def transcript_coverage(p):
    # Preserve full transcripts created by older builds.
    if p.get('segments') and p.get('transcription_scope') != 'clips':
        return [(0, float('inf'))]
    return [(r['start'], r['end']) for r in p.get('transcript_ranges', [])]


def preview_key(p, options):
    return hashlib.sha256(json.dumps([options.model_dump(exclude={'publication'}), p.get('word_edits', {}),
        [(w['id'], w['text']) for w in p.get('words', []) if w['end']>options.start and w['start']<options.end]],
        sort_keys=True).encode()).hexdigest()[:24]


def transcribe_range(folder, p, start, end, model_name, progress):
    gaps = missing_ranges(start, end, transcript_coverage(p))
    if not gaps:
        progress('Clip captions already cached')
        return
    model = speech_model(model_name, progress)
    for a, b in gaps:
        audio = folder / ('speech-' + uuid.uuid4().hex + '.wav')
        try:
            progress(f'Extracting selected clip audio: {a:.1f}–{b:.1f}s…')
            result = subprocess.run([ffmpeg(), '-v', 'error', '-y', '-ss', str(a),
                '-i', str(folder/'source.mp4'), '-t', str(b-a), '-vn', '-ac', '1',
                '-ar', '16000', '-c:a', 'pcm_s16le', str(audio)], capture_output=True,
                text=True, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0), timeout=120)
            if result.returncode:
                raise RuntimeError('Could not extract clip audio: ' + result.stderr[-500:])
            progress(f'Transcribing only {b-a:.1f}s of clip audio…')
            segments, info = model.transcribe(str(audio), word_timestamps=True, vad_filter=True, beam_size=1)
            transcript, words = [], []
            for segment in segments:
                lo, hi = max(a, a+segment.start), min(b, a+segment.end)
                if hi <= lo:
                    continue
                transcript.append(dict(start=lo, end=hi, text=segment.text.strip()))
                for w in segment.words or []:
                    lo, hi = max(a, a+w.start), min(b, a+w.end)
                    if hi > lo:
                        words.append(dict(id=uuid.uuid4().hex, start=lo, end=hi, text=w.word.strip()))
                progress(f'Clip transcription: {min(100, int(segment.end/(b-a)*100))}%')
            p['segments'] = sorted(p.get('segments', []) + transcript, key=lambda s: s['start'])
            p['words'] = sorted(p.get('words', []) + words, key=lambda w: w['start'])
            p.setdefault('transcript_ranges', []).append(dict(start=a, end=b, model=model_name))
            p.update(transcription_scope='clips', language=info.language)
            save(folder, p)
        finally:
            audio.unlink(missing_ok=True)


def ffmpeg():
    return ffmpeg_binary()


def linked_directory(folder):
    try:
        tag = getattr(folder.lstat(), 'st_reparse_tag', None)
        return folder.is_symlink() or tag in (stat.IO_REPARSE_TAG_MOUNT_POINT, stat.IO_REPARSE_TAG_SYMLINK)
    except FileNotFoundError:
        return False


def project(pid):
    if not re.fullmatch(r'[a-f0-9]{32}', pid):
        raise HTTPException(404, 'Project not found')
    folder = DATA / pid
    if linked_directory(folder) or folder.resolve().parent != DATA.resolve() or not (folder / 'project.json').is_file():
        raise HTTPException(404, 'Project not found')
    return folder


def read(folder):
    p = json.loads((folder / 'project.json').read_text(encoding='utf-8'))
    if not isinstance(p, dict):
        raise ValueError('Invalid project metadata')
    for key in ('segments', 'words', 'clips', 'exports'):
        p.setdefault(key, [])
        if not isinstance(p[key], list):
            raise ValueError('Invalid project metadata')
    for c in p.get('clips', []):
        c.setdefault('id', uuid.uuid5(uuid.NAMESPACE_URL, f"{folder.name}:{c['start']}:{c['end']}").hex)
    return p


def save(folder, value):
    temp = folder / 'project.tmp'
    temp.write_text(json.dumps(value, ensure_ascii=False), encoding='utf-8')
    for attempt in range(5):
        try:
            temp.replace(folder / 'project.json')
            break
        except PermissionError:
            # Antivirus/indexing can briefly hold a Windows/OneDrive manifest.
            # Replacing stays atomic: a failed attempt leaves the prior save intact.
            if attempt == 4:
                raise
            time.sleep(.025 * 2**attempt)


def suggest(segments, minimum=20, maximum=60):
    candidates = []
    for i, segment in enumerate(segments):
        group = []
        for current in segments[i:]:
            if current['end'] - segment['start'] > maximum:
                break
            group.append(current)
        if not group or group[-1]['end'] - segment['start'] < minimum:
            continue
        text = ' '.join(s['text'].strip() for s in group)
        words = re.findall(r'\w+', text.lower())
        hooks = sum(w in {'why', 'how', 'secret', 'mistake', 'never', 'best', 'learn', 'because', 'imagine'} for w in words)
        score = round(min(99, 40 + hooks * 5 + len(set(words)) / max(1, len(words)) * 25 + (8 if text.rstrip().endswith(('.', '!', '?')) else 0)))
        candidates.append(dict(start=segment['start'], end=group[-1]['end'], title=' '.join(text.split()[:10]), text=text, score=score))
    chosen = []
    for candidate in sorted(candidates, key=lambda c: c['score'], reverse=True):
        if all(max(0, min(candidate['end'], c['end']) - max(candidate['start'], c['start'])) < 0.3 * min(candidate['end']-candidate['start'], c['end']-c['start']) for c in chosen):
            chosen.append(candidate)
        if len(chosen) == 8:
            break
    return chosen


def stamp(seconds):
    cs = max(0, round(seconds * 100))
    return f'{cs//360000}:{cs//6000%60:02}:{cs//100%60:02}.{cs%100:02}'


def captions(segments, start, end):
    header = '''[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,Arial,64,&H00FFFFFF,&H000000FF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,4,1,2,70,70,250,1
[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
'''
    lines = []
    for s in segments:
        if s['end'] <= start or s['start'] >= end:
            continue
        text = s['text'].replace('\\', '').replace('{', '').replace('}', '').replace('\n', ' ').strip()
        lines.append(f"Dialogue: 0,{stamp(max(s['start'], start)-start)},{stamp(min(s['end'],end)-start)},Default,,0,0,0,,{text}")
    return header + '\n'.join(lines)


def caption_phrases(words, start, end, edits=None, theme=None):
    """Use real word times; never stretch a caption across a long pause."""
    theme = theme or CaptionTheme()
    phrases, group, line_text, line_count = [], [], '', 1
    for source in words:
        if source['end'] <= start or source['start'] >= end:
            continue
        word = dict(source, text=(edits or {}).get(source['id'], source['text']))
        word['start'], word['end'] = max(start, word['start']), min(end, word['end'])
        if word['end'] <= word['start']:
            continue
        candidate = (line_text+' '+word['text']).strip()
        overflow = bool(group) and text_width(candidate, theme) > theme.max_width
        split = bool(group) and (word['start'] - group[-1]['end'] > .6 or
                                  word['end'] - group[0]['start'] > 4 or
                                  (overflow and line_count >= theme.lines))
        if split:
            phrases.append(group)
            group = []
            line_text, line_count = '', 1
        elif overflow:
            word['line_break'] = True
            line_text = ''
            line_count += 1
        line_text = (line_text+' '+word['text']).strip()
        group.append(word)
        if word['text'].endswith(('.', '!', '?')):
            phrases.append(group)
            group = []
            line_text, line_count = '', 1
    if group:
        phrases.append(group)
    return phrases


def word_captions(p, start, end, style, theme=None):
    theme = theme or CaptionTheme()
    def apply_styles(value):
        a=value.index('Style: Default,');b=value.index('[Events]')
        return value[:a]+style_lines(theme)+value[b:]
    if not p.get('words'):
        result = apply_styles(captions(p.get('segments', []), start, end))
        if theme.background:
            result += '\n'+'\n'.join(line.replace('Dialogue: 0,','Dialogue: -1,',1).replace(',Default,',',Backdrop,',1) for line in result.splitlines() if line.startswith('Dialogue: 0,'))
        return result
    header = apply_styles(captions([], start, end))
    events = []
    def clean(text):
        return text.replace('\\', '').replace('{', '').replace('}', '').replace('\n', ' ')
    def join(phrase, active=None):
        return ''.join((r'\N' if w.get('line_break') else (' ' if j else ''))+
                       ((f'{{\\c{ass_color(theme.highlight)}}}'+clean(w['text'])+f'{{\\c{ass_color(theme.color)}}}') if j==active else clean(w['text'])) for j,w in enumerate(phrase))
    def event(a, b, text, plain):
        if round(b * 100) > round(a * 100):
            if theme.background:
                events.append(f'Dialogue: -1,{stamp(a-start)},{stamp(b-start)},Backdrop,,0,0,0,,{plain}')
            events.append(f'Dialogue: 0,{stamp(a-start)},{stamp(b-start)},Default,,0,0,0,,{text}')
    for phrase in caption_phrases(p['words'], start, end, p.get('word_edits'), theme):
        text = join(phrase)
        if style == 'phrase':
            event(phrase[0]['start'], phrase[-1]['end'], text, text)
            continue
        cursor = phrase[0]['start']
        for i, word in enumerate(phrase):
            event(cursor, word['start'], text, text)
            event(word['start'], word['end'], join(phrase, i), text)
            cursor = word['end']
    return header + '\n'.join(events)


def export_subtitles(p, options):
    result = (word_captions(p, options.start, options.end, options.caption_style, options.caption_theme)
              if options.captions else captions([], options.start, options.end))
    if options.headline.strip():
        style = ('Style: Headline,Arial,70,&H00FFFFFF,&H000000FF,&H00000000,&H80000000,'
                 '-1,0,0,0,100,100,0,0,1,4,1,8,90,90,180,1\n')
        result = result.replace('[Events]', style + '[Events]')
        text = options.headline.replace('\\', '').replace('{', '').replace('}', '')
        text = r'\N'.join(textwrap.wrap(' '.join(text.split()), width=24))
        result += f'\nDialogue: 1,0:00:00.00,{stamp(min(5,options.end-options.start))},Headline,,0,0,0,,{text}'
    return result


def ensure_podcast_camera(folder, p, options, progress, force=False):
    if options.layout!='podcast' or (options.speaker_shots and not force):
        return
    from podcast import track_speakers
    progress('Podcast mode: detecting speakers before rendering…')
    result=track_speakers(folder/'source.mp4',options.start,options.end,options.speaker_hold,
                          getattr(options,'max_faces',4),ffmpeg(),progress)
    if not result.get('shots'):
        raise RuntimeError('No camera timeline was detected. Adjust the clip or add camera points before rendering.')
    options.speaker_shots=[SpeakerShot(at=s['at'],x=s['x']) for s in result['shots']]
    if options.clip_id:
        p.setdefault('clip_edits',{})[options.clip_id]=options.model_dump(exclude={'max_faces'})
        p.setdefault('speaker_tracking',{})[options.clip_id]={**{k:v for k,v in result.items() if k!='shots'},
                                                            'start':options.start,'end':options.end}
        p.get('clip_previews',{}).pop(options.clip_id,None)
    save(folder,p)


def task(pid, operation, options):
    folder = project(pid)
    try:
        with lock:
            jobs[pid] = {'status': 'running', 'message': 'Starting local processing…', 'operation': operation}
            if operation == 'analyze': jobs[pid]['progress'] = 0
        p = read(folder)
        def progress(message, percent=None):
            with lock:
                jobs[pid]['message'] = message
                if percent is not None:
                    jobs[pid]['progress'] = max(jobs[pid].get('progress', 0), min(99, round(percent)))
        if operation == 'analyze' and options.discovery == 'smart_ai':
            progress('Checking local AI model…', 0)
            check_model(options.ai_model, vision=False)
            duration = p.get('duration') or duration_of(folder/'source.mp4', ffmpeg())
            # 1) Transcribe the whole video once (already-transcribed ranges are reused).
            def transcript_progress(message):
                match = re.search(r'(\d+)%', message)
                if match:
                    progress(f'Transcribing the video so the AI can read it… {match.group(1)}%', int(match.group(1)) * .45)
                elif message.startswith(('Extracting', 'Transcribing only')):
                    progress('Transcribing the video so the AI can read it…')
                else:
                    progress(message)
            transcribe_range(folder, p, 0, duration, options.model, transcript_progress)
            # 2) The local model reads the transcript and picks moments.
            words = [{**w, 'text': p.get('word_edits', {}).get(w['id'], w['text'])} for w in p.get('words', [])]
            clips = find_clips(words, p.get('segments', []), duration, options.minimum, options.maximum,
                               options.ai_model, options.content_type,
                               lambda message, share: progress(message, 45 + 50 * share))
            kept = [c for c in p.get('clips', []) if c['id'] in p.get('clip_edits', {})]
            for c in clips:
                c['id'] = uuid.uuid4().hex
            progress('Saving discovered clips…', 97)
            p.update(clips=kept+clips, duration=duration, discovery=options.discovery)
            save(folder, p)
        elif operation == 'analyze':
            if options.discovery == 'local_ai':
                progress('Checking local vision model…')
                check_model(options.ai_model)
            progress('Scanning audio activity without transcription…')
            scan_share = 95 if options.discovery == 'audio_activity' else 25
            def scan_progress(message):
                match = re.search(r'(\d+(?:\.\d+)?)%', message)
                progress(message, float(match.group(1)) * scan_share / 100 if match else None)
            clips, duration = scan_video(folder/'source.mp4', ffmpeg(), options.minimum, options.maximum, scan_progress)
            progress('Selecting highlight candidates…', scan_share)
            if options.discovery in ('local_ai', 'repo_virality'):
                reviewed = []
                for i, clip in enumerate(clips):
                    progress(f'Preparing benchmark candidate {i+1}/{len(clips)}…')
                    transcribe_range(folder, p, clip['start'], clip['end'], options.model, progress)
                    words = [p.get('word_edits', {}).get(w['id'], w['text']) for w in p.get('words', [])
                             if w['end'] > clip['start'] and w['start'] < clip['end']]
                    transcript = ' '.join(words) if words else ' '.join(s['text'] for s in p.get('segments', [])
                                    if s['end'] > clip['start'] and s['start'] < clip['end'])
                    report = repository_score(folder/'source.mp4', clip, transcript, ffmpeg(), progress)
                    result = {**clip, 'text': transcript[:2000], 'discovery': 'repo_virality'}
                    if options.discovery == 'local_ai':
                        progress(f'Local AI: reviewing conversation and frames {i+1}/{len(clips)}…')
                        result = review_clip(folder/'source.mp4', clip, transcript, options.ai_model,
                                             options.content_type, ffmpeg())
                        result['editorial_score'] = result['score']
                    result.update(score=report['score'], virality_review=report)
                    reviewed.append(result)
                    progress(f'Reviewed candidate {i+1}/{len(clips)}', 25 + 70 * (i+1) / len(clips))
                clips = sorted(reviewed, key=lambda c: c['score'], reverse=True)
            # Keep saved/custom clips and every existing word correction.
            kept = [c for c in p.get('clips', []) if c['id'] in p.get('clip_edits', {})]
            for c in clips:
                c['id'] = uuid.uuid4().hex
            progress('Saving discovered clips…', 97)
            p.update(clips=kept+clips, duration=duration, discovery=options.discovery)
            save(folder, p)
        elif operation == 'transcribe':
            transcribe_range(folder, p, options.start, options.end, options.model, progress)
        elif operation == 'track-speakers':
            options.layout='podcast'
            ensure_podcast_camera(folder,p,options,progress,force=True)
        elif operation == 'detect-webcam':
            from webcam import detect_webcam
            result=detect_webcam(folder/'source.mp4',options.start,options.end,ffmpeg(),progress)
            p.setdefault('webcam_detection',{})[options.clip_id]=result
            if result['detected']:
                settings=options.model_dump(exclude={'publication'})
                settings.update(layout='gameplay',**result['candidate'])
                # Validate detector-derived bounds before replacing any saved framing.
                settings=Export(**settings).model_dump(exclude={'publication'})
                p.setdefault('clip_edits',{})[options.clip_id]=settings
                p.get('clip_previews',{}).pop(options.clip_id,None)
            save(folder,p)
        elif operation == 'repair-playback':
            source = folder/'source.mp4'
            playable = folder/'playable.mp4'
            metadata = prepare_video(source, playable, ffmpeg(), progress)
            backup = folder/'source-before-playback-repair.mp4'
            moved = False
            try:
                if not backup.exists():
                    source.rename(backup)
                    moved = True
                playable.replace(source)
            except OSError:
                if moved and not source.exists():
                    backup.rename(source)
                raise
            if not p.get('duration') and metadata.get('duration'):
                p['duration'] = metadata['duration']
            p['playback_prepared'] = True
            save(folder, p)
        else:
            ensure_podcast_camera(folder,p,options,progress)
            if options.captions:
                transcribe_range(folder, p, options.start, options.end, options.model, progress)
            progress('Rendering selected clip…')
            name = 'preview-' + preview_key(p, options) if operation == 'preview' else uuid.uuid4().hex
            ass = folder / f'{name}.ass'
            ass.write_text(export_subtitles(p, options), encoding='utf-8')
            graph = framing_graph(options, ass.name if options.captions or options.headline.strip() else None,
                                  **(dict(width=360,height=640) if operation=='preview' else {}))
            if operation == 'preview':
                graph = graph.replace('[out]', '[full]')+';[full]scale=360:-2,fps=24[out]'
            command = [ffmpeg(), '-y', '-ss', str(options.start), '-i', 'source.mp4', '-t', str(options.end-options.start)]
            command += ['-filter_complex', graph, '-map', '[out]', '-map', '0:a:0?']
            command += ['-filter_complex_threads', '2', '-threads', '4']
            command += video_encoder_args(ffmpeg(), operation == 'preview')
            command += ['-c:a', 'aac',
                        '-movflags', '+faststart', f'{name}.mp4']
            result = subprocess.run(command, cwd=folder, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0), capture_output=True, text=True)
            if result.returncode:
                raise RuntimeError(result.stderr[-1800:])
            if operation == 'preview':
                p.setdefault('clip_previews', {})[options.clip_id] = dict(file=f'{name}.mp4',
                    key=preview_key(p, options), settings=options.model_dump())
            else:
                p.setdefault('exports', []).append(f'{name}.mp4')
                p.setdefault('export_details', {})[f'{name}.mp4'] = {
                    'created_at': datetime.now(timezone.utc).isoformat(),
                    'settings': options.model_dump(), 'word_edits': dict(p.get('word_edits', {}))}
                p['framing'] = options.model_dump(include={'layout', 'focus_x', 'focus_y', 'facecam', 'gameplay', 'speaker_shots', 'speaker_smooth', 'speaker_hold'})
            save(folder, p)
            ass.unlink(missing_ok=True)
            if operation=='export' and options.publication:
                publisher.enqueue(pid,f'{name}.mp4',options.publication)
        with lock:
            message = 'Clips ready. Preview a moment, then transcribe only the clip you want.' if operation == 'analyze' else 'Clip captions ready' if operation == 'transcribe' else 'Captioned clip preview ready' if operation == 'preview' else 'Export ready'
            if operation=='analyze' and options.discovery=='smart_ai':
                message=f'{len(clips)} AI-picked clips ready, best first. Captions are already transcribed. Open “Why this pick?” on a clip for the reasoning.'
            if operation=='analyze' and options.discovery=='local_ai':
                message='Repository benchmark and local AI review ready. Scores are synthetic benchmark estimates, not viral probabilities.'
            if operation=='analyze' and options.discovery=='repo_virality':
                message='Repository benchmark ready. Open the breakdown for measured signals, assumptions and limitations.'
            if operation=='track-speakers':
                message='Podcast camera ready. Open the clip to review camera points, then create its styled preview.'
            if operation=='detect-webcam':
                message=result['message']
            if operation=='repair-playback':
                message='Video prepared for playback. Original backup, clip edits, captions, and exports were preserved.'
            jobs[pid] = {'status': 'done', 'message': message, 'operation': operation}
            if operation == 'analyze': jobs[pid]['progress'] = 100
            if operation=='preview':
                jobs[pid].update(preview_file=f'{name}.mp4',clip_id=options.clip_id)
    except Exception as exc:
        logging.exception('Project %s: %s failed', pid, operation)
        with lock:
            jobs[pid] = {'status': 'error', 'message': str(exc), 'operation': operation}


def import_task(pid):
    folder = project(pid)
    p = read(folder)
    try:
        with lock:
            jobs[pid] = {'status': 'running', 'message': 'Resolving video link…'}
        p['import_status'] = 'running'
        save(folder, p)
        def progress(message):
            with lock:
                jobs[pid]['message'] = message
        if p.get('uploaded_source'):
            filename = p['uploaded_source']
            if not re.fullmatch(r'uploaded-source\.(mp4|mov|mkv|webm|avi|m4v)', filename):
                raise ValueError('The uploaded file is not available for preparation')
            source = folder / filename
            metadata = prepare_video(source, folder/'source.mp4', ffmpeg(), progress)
        else:
            source = None
            metadata = download_video(p['source_url'], folder, p['import_quality'], progress, ffmpeg())
        if p.get('custom_name'):
            metadata.pop('name', None)
        p.update(metadata, import_status='done', source_ready=True, import_error=None)
        if source is not None:
            p.pop('uploaded_source', None)
        save(folder, p)
        if source is not None:
            try:
                source.unlink()  # Only our upload copy, after the prepared MP4 and manifest are saved.
            except OSError:
                logging.warning('Could not remove upload staging copy for %s', pid)
        with lock:
            jobs[pid] = {'status': 'done', 'message': 'Video imported. Find clips scans activity without transcribing the whole video.'}
    except Exception as exc:
        logging.exception('Video import failed for %s', pid)
        message = str(exc).removeprefix('ERROR: ')[:800]
        p.update(import_status='error', import_error=message, source_ready=False)
        save(folder, p)
        with lock:
            jobs[pid] = {'status': 'error', 'message': 'Import failed: '+message}


class Analyze(BaseModel):
    model: str = Field(default='base', pattern='^(tiny|base|small|medium)$')
    minimum: int = Field(default=20, ge=5, le=180)
    maximum: int = Field(default=60, ge=5, le=180)
    discovery: Literal['smart_ai', 'audio_activity', 'local_ai', 'repo_virality'] = 'audio_activity'
    content_type: Literal['conversation', 'gameplay', 'mixed'] = 'mixed'
    ai_model: str = Field(default='gemma3:12b', min_length=1, max_length=100, pattern=r'^[a-zA-Z0-9_.:/-]+$')


class LinkImport(BaseModel):
    url: str = Field(max_length=2048)
    quality: int = Field(default=1080)

    @model_validator(mode='after')
    def validate_link(self):
        self.url = canonical_video_url(self.url)
        if self.quality not in (720, 1080):
            raise ValueError('Choose 720p or 1080p')
        return self


@app.post('/api/import-link')
def import_link(options: LinkImport):
    pid = uuid.uuid4().hex
    folder = DATA / pid
    folder.mkdir()
    p = dict(id=pid, name='Importing linked video', source_url=options.url,
             import_quality=options.quality, import_status='queued', source_ready=False,
             segments=[], words=[], clips=[], exports=[])
    save(folder, p)
    with lock:
        jobs[pid] = {'status': 'queued', 'message': 'Video import queued'}
    pool.submit(import_task, pid)
    return p


@app.post('/api/projects/{pid}/retry-import')
def retry_import(pid: str):
    with lock:
        folder = project(pid)
        p = read(folder)
        if not (p.get('source_url') or p.get('uploaded_source')) or p.get('source_ready'):
            raise HTTPException(400, 'This project does not need an import retry')
        if jobs.get(pid, {}).get('status') in ('queued', 'running'):
            raise HTTPException(409, 'The import is already running')
        p.update(import_status='queued', import_error=None)
        save(folder, p)
        jobs[pid] = {'status': 'queued', 'message': 'Video import queued'}
    pool.submit(import_task, pid)
    return {'ok': True}


class Region(BaseModel):
    x: float = Field(default=0, ge=0, le=1, allow_inf_nan=False)
    y: float = Field(default=0, ge=0, le=1, allow_inf_nan=False)
    width: float = Field(default=1, ge=.02, le=1, allow_inf_nan=False)
    height: float = Field(default=1, ge=.02, le=1, allow_inf_nan=False)

    @model_validator(mode='after')
    def fits_source(self):
        if self.x + self.width > 1.000001 or self.y + self.height > 1.000001:
            raise ValueError('Region must fit inside the source image')
        return self


class SpeakerShot(BaseModel):
    at: float = Field(ge=0, le=864000, allow_inf_nan=False)
    x: float = Field(ge=0, le=1, allow_inf_nan=False)


class Framing(BaseModel):
    layout: str = Field(default='vertical', pattern='^(vertical|fill|fit|gameplay|podcast|original)$')
    focus_x: float = Field(default=.5, ge=0, le=1, allow_inf_nan=False)
    focus_y: float = Field(default=.5, ge=0, le=1, allow_inf_nan=False)
    fit_scale: float = Field(default=1.0, ge=.4, le=3, allow_inf_nan=False)  # Fit + blur picture size
    facecam: Region = Field(default_factory=lambda: Region(width=.25, height=.3))
    gameplay: Region = Field(default_factory=Region)
    speaker_shots: list[SpeakerShot] = Field(default_factory=list,max_length=600)
    speaker_smooth: float = Field(default=.35, ge=0, le=2, allow_inf_nan=False)
    speaker_hold: float = Field(default=2, ge=1, le=8, allow_inf_nan=False)

    @model_validator(mode='after')
    def ordered_camera_points(self):
        if any(b.at<=a.at for a,b in zip(self.speaker_shots,self.speaker_shots[1:])):
            raise ValueError('Camera points must have unique, increasing source timestamps')
        return self


class Export(Framing):
    start: float = Field(ge=0, allow_inf_nan=False)
    end: float = Field(gt=0, allow_inf_nan=False)
    captions: bool = True
    caption_style: str = Field(default='karaoke', pattern='^(phrase|karaoke)$')
    headline: str = Field(default='', max_length=90)
    title: str = Field(default='', max_length=120)
    clip_id: str | None = Field(default=None, pattern='^[a-f0-9]{32}$')
    caption_theme: CaptionTheme = Field(default_factory=CaptionTheme)
    model: str = Field(default='base', pattern='^(tiny|base|small|medium)$')
    publication: PublishPlan | None = None


class CaptionPreview(Export):
    at: float = Field(ge=0, allow_inf_nan=False)


class TrackPodcast(Export):
    max_faces: int = Field(default=4,ge=1,le=6)


@app.post('/api/projects/{pid}/track-speakers')
def track_podcast(pid: str, options: TrackPodcast):
    folder=project(pid);p=read(folder)
    if not options.clip_id or not any(c['id']==options.clip_id for c in p.get('clips',[])):
        raise HTTPException(400,'Save the clip before tracking its speakers')
    if not 0<options.end-options.start<=600:
        raise HTTPException(400,'Track a selected clip up to 600 seconds long')
    duration=p.get('duration') or duration_of(folder/'source.mp4',ffmpeg())
    if options.end>duration+.05:
        raise HTTPException(400,'Clip end exceeds the video duration')
    return submit(pid,'track-speakers',options)


@app.post('/api/projects/{pid}/detect-webcam')
def detect_clip_webcam(pid: str, options: Export):
    folder=project(pid);p=read(folder)
    if not options.clip_id or not any(c['id']==options.clip_id for c in p.get('clips',[])):
        raise HTTPException(400,'Save the clip before detecting its webcam')
    if not 0<options.end-options.start<=600:
        raise HTTPException(400,'Detect a webcam in a selected clip up to ten minutes long')
    duration=p.get('duration') or duration_of(folder/'source.mp4',ffmpeg())
    if options.end>duration+.05:
        raise HTTPException(400,'Clip end exceeds the video duration')
    return submit(pid,'detect-webcam',options)


@app.get('/api/fonts/{name}/{bold}')
def caption_font(name: str, bold: bool):
    try:
        return FileResponse(font_path(name, bold), media_type='font/ttf')
    except ValueError as exc:
        raise HTTPException(404, str(exc))


@app.post('/api/projects/{pid}/caption-preview')
def caption_preview(pid: str, options: CaptionPreview):
    folder = project(pid)
    if options.layout=='podcast' and not options.speaker_shots:
        raise HTTPException(409,'Create a styled preview first. Podcast mode needs a detected camera timeline.')
    if options.layout == 'original':
        raise HTTPException(400, 'Choose a vertical layout for caption preview')
    if not options.start <= options.at < options.end:
        raise HTTPException(400, 'Seek to a frame within the selected clip range')
    p=read(folder)
    token=uuid.uuid4().hex
    ass=folder/(token+'.ass');target=folder/(token+'.png')
    ass.write_text(export_subtitles(p,options),encoding='utf-8')
    graph=f'[0:v]setpts=PTS+{options.at-options.start}/TB[timed];'+framing_graph(options,ass.name).replace('[0:v]','[timed]')
    try:
        r=subprocess.run([ffmpeg(),'-y','-ss',str(options.at),'-i','source.mp4','-filter_complex',graph,'-map','[out]','-frames:v','1','-fps_mode','passthrough','-threads','1',target.name],cwd=folder,creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),capture_output=True,text=True,timeout=45)
        if r.returncode or not target.is_file():
            raise HTTPException(400,'Could not render this caption frame. Choose a timestamp within the video.')
    except Exception:
        ass.unlink(missing_ok=True);target.unlink(missing_ok=True)
        raise
    from starlette.background import BackgroundTask
    def cleanup():
        ass.unlink(missing_ok=True);target.unlink(missing_ok=True)
    return FileResponse(target,media_type='image/png',background=BackgroundTask(cleanup))


class ClipEdit(Export):
    @model_validator(mode='after')
    def valid_duration(self):
        if self.end <= self.start or self.end-self.start > 600:
            raise ValueError('Choose a clip between 0 and 600 seconds long')
        if self.layout == 'original' and (self.captions or self.headline.strip()):
            raise ValueError('Choose a vertical layout for captions or a headline')
        if not self.title.strip():
            raise ValueError('Give this clip a title')
        return self


@app.post('/api/projects/{pid}/clips')
def save_clip(pid: str, options: ClipEdit):
    folder = project(pid)
    with lock:
        if jobs.get(pid, {}).get('status') in ('queued', 'running'):
            raise HTTPException(409, 'Wait for processing to finish before saving clips')
        p = read(folder)
        cid = options.clip_id or uuid.uuid4().hex
        if options.clip_id and not any(c['id'] == cid for c in p.get('clips', [])):
            raise HTTPException(404, 'Clip not found')
        record = options.model_dump()
        record['clip_id'] = cid
        if p.get('clip_edits', {}).get(cid) != record:
            p.get('clip_previews', {}).pop(cid, None)
        p.setdefault('clip_edits', {})[cid] = record
        if not options.clip_id:
            p.setdefault('clips', []).append(dict(id=cid, start=options.start, end=options.end,
                                                  title=options.title.strip(), text='', score=None))
        save(folder, p)
    return {'clip_id': cid, 'project': p}


class WordEdits(BaseModel):
    edits: dict[str, str]


@app.post('/api/projects/{pid}/framing')
def save_framing(pid: str, options: Framing):
    folder = project(pid)
    with lock:
        if jobs.get(pid, {}).get('status') in ('queued', 'running'):
            raise HTTPException(409, 'Wait for processing to finish before saving framing')
        p = read(folder)
        p['framing'] = options.model_dump()
        p['clip_previews'] = {cid: value for cid, value in p.get('clip_previews', {}).items()
                              if cid in p.get('clip_edits', {})}
        save(folder, p)
    return {'ok': True}


@app.post('/api/projects/{pid}/preview')
def framing_preview(pid: str, options: Export):
    folder = project(pid)
    if options.layout=='podcast' and not options.speaker_shots:
        raise HTTPException(409,'Create a styled preview first to detect speakers, or add camera points manually.')
    name = uuid.uuid4().hex + '.png'
    target = folder / name
    try:
        result = subprocess.run(
            [ffmpeg(), '-y', '-ss', str(options.start), '-i', 'source.mp4',
             '-filter_complex', framing_graph(options), '-map', '[out]',
             '-frames:v', '1', '-threads', '1', name],
            cwd=folder, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0), capture_output=True, text=True, timeout=45)
        if result.returncode or not target.exists():
            raise HTTPException(400, 'Could not preview this frame. Choose a timestamp within the video.')
    except subprocess.TimeoutExpired:
        raise HTTPException(408, 'Preview timed out. Try a shorter source or a different timestamp.')
    from starlette.background import BackgroundTask
    return FileResponse(target, media_type='image/png', background=BackgroundTask(target.unlink, missing_ok=True))


@app.post('/api/projects/{pid}/words')
def edit_words(pid: str, options: WordEdits):
    folder = project(pid)
    with lock:
        if jobs.get(pid, {}).get('status') in ('queued', 'running'):
            raise HTTPException(409, 'Wait for processing to finish before editing captions')
        p = read(folder)
        originals = {w['id']: w['text'] for w in p.get('words', [])}
        if not options.edits.keys() <= originals.keys():
            raise HTTPException(400, 'Unknown word ID; reload the project')
        edits = {}
        for key, value in options.edits.items():
            value = value.strip()
            if not value or len(value) > 80 or any(c in value for c in '\\{}\r\n'):
                raise HTTPException(400, 'Use 1–80 characters without braces, backslashes, or line breaks')
            if value != originals[key]:
                edits[key] = value
        p['word_edits'] = edits
        p.pop('clip_previews', None)
        save(folder, p)
    return p


def submit(pid, operation, options):
    with lock:
        folder = project(pid)
        if not (folder / 'source.mp4').exists() or read(folder).get('source_ready') is False:
            raise HTTPException(409, 'Finish importing the video before processing it')
        if jobs.get(pid, {}).get('status') in ('queued', 'running'):
            raise HTTPException(409, 'This project already has a job running')
        jobs[pid] = {'status': 'queued', 'message': 'Queued', 'operation': operation}
        if operation == 'analyze': jobs[pid]['progress'] = 0
    pool.submit(task, pid, operation, options)
    return {'ok': True}


@app.get('/')
def index():
    theme = ui_preferences()['theme']
    source = (ROOT / 'static/index.html').read_text(encoding='utf-8')
    return HTMLResponse(source.replace('<html lang="en">', f'<html lang="en" data-theme="{theme}">', 1),
                        headers={'Cache-Control': 'no-store'})


class UIPreferences(BaseModel):
    theme: Literal['light', 'dark']


@app.get('/api/preferences')
def ui_preferences():
    try:
        return UIPreferences.model_validate_json((DATA / 'ui-settings.json').read_text(encoding='utf-8')).model_dump()
    except (OSError, ValueError):
        return {'theme': 'light'}


@app.post('/api/preferences')
def save_ui_preferences(options: UIPreferences):
    with lock:
        try:
            temporary = DATA / 'ui-settings.tmp'
            temporary.write_text(options.model_dump_json(), encoding='utf-8')
            temporary.replace(DATA / 'ui-settings.json')
        except OSError as exc:
            raise HTTPException(503, 'Could not save the appearance preference. Try again') from exc
    return options.model_dump()


@app.get('/api/projects')
def projects():
    result = []
    for f in DATA.glob('*/project.json'):
        if not re.fullmatch(r'[a-f0-9]{32}', f.parent.name) or linked_directory(f.parent):
            continue
        try:
            p = read(f.parent)
            result.append(dict(id=f.parent.name, name=p.get('name') or 'Untitled project',
                               source_ready=p.get('source_ready', True), duration=p.get('duration'),
                               updated_at=f.stat().st_mtime, clip_count=len(p.get('clips', [])),
                               import_status=p.get('import_status'), processing=jobs.get(f.parent.name, {}).get('status') in ('queued','running')))
        except (OSError, ValueError, TypeError, AttributeError, KeyError):
            result.append(dict(id=f.parent.name, name=f'Unreadable project {f.parent.name[:8]}',
                               source_ready=False, metadata_error=True, updated_at=0, clip_count=0))
    result.sort(key=lambda p: p['updated_at'], reverse=True)
    return result


class ProjectName(BaseModel):
    name: str = Field(min_length=1, max_length=160)

    @model_validator(mode='after')
    def trimmed(self):
        self.name = ' '.join(self.name.split())
        if not self.name:
            raise ValueError('Give the project a name')
        return self


@app.patch('/api/projects/{pid}')
def rename_project(pid: str, options: ProjectName):
    with lock:
        folder = project(pid)
        if jobs.get(pid, {}).get('status') in ('queued', 'running'):
            raise HTTPException(409, 'Wait for processing to finish before renaming this project')
        p = read(folder)
        p['name'] = options.name
        p['custom_name'] = True
        save(folder, p)
    return dict(id=pid, name=p['name'])


def trash_root():
    folder = DATA / '.trash'
    if linked_directory(folder) or folder.resolve().parent != DATA.resolve():
        raise HTTPException(409, 'The project trash folder is not a local library folder')
    folder.mkdir(exist_ok=True)
    return folder


@app.get('/api/trash')
def deleted_projects():
    result = []
    for folder in trash_root().iterdir():
        if not re.fullmatch(r'[a-f0-9]{32}', folder.name) or linked_directory(folder):
            continue
        try:
            p = read(folder)
            result.append(dict(id=folder.name, name=p['name']))
        except (OSError, ValueError, TypeError, AttributeError, KeyError):
            if (folder/'project.json').is_file():
                result.append(dict(id=folder.name, name=f'Unreadable project {folder.name[:8]}'))
    return result


@app.delete('/api/projects/{pid}')
def delete_project(pid: str):
    # Share the processing and upload queue locks so a new job cannot start
    # between the busy check and the atomic move. No video data is erased.
    with lock, publisher.lock:
        folder = project(pid)
        if jobs.get(pid, {}).get('status') in ('queued', 'running') or any(
            r['pid'] == pid and r['state'] in ('queued', 'uploading', 'processing')
            for r in publisher.records.values()
        ):
            raise HTTPException(409, 'Wait for this project to finish processing or uploading before deleting it')
        destination = trash_root() / pid
        if destination.exists():
            raise HTTPException(409, 'A deleted copy already exists. Restore it first')
        try:
            move_project_folder(folder, destination)
        except OSError as exc:
            raise HTTPException(409, 'Close video previews and try deleting again. The project is still in your library') from exc
        jobs.pop(pid, None)
    return dict(ok=True)


@app.post('/api/trash/{pid}/restore')
def restore_project(pid: str):
    if not re.fullmatch(r'[a-f0-9]{32}', pid):
        raise HTTPException(404, 'Deleted project not found')
    with lock:
        folder = trash_root() / pid
        if linked_directory(folder) or not (folder / 'project.json').is_file():
            raise HTTPException(404, 'Deleted project not found')
        destination = DATA / pid
        if destination.exists():
            raise HTTPException(409, 'A project with this ID already exists in your library')
        try:
            move_project_folder(folder, destination)
        except OSError as exc:
            raise HTTPException(409, 'Could not restore this project. Try again after closing its video previews') from exc
    return dict(id=pid)


def move_project_folder(source, destination):
    # Brief antivirus/cloud-sync handles should not immediately fail a user action.
    # Rename remains atomic; never remove a destination or merge project contents.
    for attempt in range(5):
        try:
            source.rename(destination)
            return
        except PermissionError:
            if attempt == 4:
                raise
            time.sleep(.025 * 2**attempt)


class PermanentDelete(BaseModel):
    confirmed: bool = False


@app.delete('/api/trash/{pid}')
def permanently_delete_project(pid: str, options: PermanentDelete):
    if not options.confirmed:
        raise HTTPException(400, 'Confirm permanent deletion first. This cannot be undone')
    if not re.fullmatch(r'[a-f0-9]{32}', pid):
        raise HTTPException(404, 'Deleted project not found')
    with lock, publisher.lock:
        root = trash_root().resolve()
        folder = root / pid
        if linked_directory(folder) or folder.resolve().parent != root or not (folder / 'project.json').is_file():
            raise HTTPException(404, 'Deleted project not found')
        if jobs.get(pid, {}).get('status') in ('queued', 'running') or any(
            r['pid'] == pid and r['state'] in ('queued', 'uploading', 'processing')
            for r in publisher.records.values()
        ):
            raise HTTPException(409, 'Wait for this project to finish processing or uploading')
        # Refuse linked folders anywhere in the tree before removing any files.
        # This also protects Windows directory junction targets outside trash.
        def scan_error(exc):
            raise HTTPException(409, 'Could not inspect all project files. Close video previews and try again') from exc
        for directory, children, _ in os.walk(folder, followlinks=False, onerror=scan_error):
            if linked_directory(Path(directory)) or any(linked_directory(Path(directory) / name) for name in children):
                raise HTTPException(409, 'This project contains a linked folder and cannot be permanently deleted here')
        metadata = (folder / 'project.json').read_bytes()
        def remove_readonly(function, filename, exc):
            # Windows/OneDrive can mark media and folders read-only. Change only
            # that attribute inside this already validated project, then retry.
            target = Path(filename)
            if not isinstance(exc, PermissionError) or target.resolve().is_relative_to(folder.resolve()) is False:
                raise exc
            if linked_directory(target) or target.stat().st_mode & stat.S_IWRITE:
                raise exc
            target.chmod(target.stat().st_mode | stat.S_IWRITE)
            function(filename)
        try:
            shutil.rmtree(folder, onexc=remove_readonly)
        except OSError as exc:
            # Keep a failed, partially removed project visible so deletion can
            # be retried even if rmtree removed its manifest before failing.
            if folder.is_dir() and not (folder / 'project.json').exists():
                (folder / 'project.json').write_bytes(metadata)
            raise HTTPException(409, 'Some files could not be removed. Close video previews and retry permanent deletion') from exc
        jobs.pop(pid, None)
    return dict(ok=True)


@app.post('/api/projects')
async def upload(file: UploadFile):
    suffix = Path(file.filename or '').suffix.lower()
    if suffix not in ('.mp4', '.mov', '.mkv', '.webm', '.avi', '.m4v'):
        raise HTTPException(400, 'Choose a video file')
    pid = uuid.uuid4().hex
    folder = DATA / pid
    folder.mkdir()
    p = dict(id=pid, name=Path(file.filename).name, segments=[], words=[], clips=[], exports=[],
             source_ready=False, import_status='receiving', uploaded_source='uploaded-source'+suffix)
    save(folder, p)
    with lock:
        jobs[pid] = dict(status='running', message='Receiving uploaded video…')
    try:
        received = 0
        with (folder / p['uploaded_source']).open('wb') as output:
            while chunk := await file.read(1024 * 1024):
                output.write(chunk)
                received += len(chunk)
        if not received:
            raise HTTPException(400, 'This file is empty. Choose a video file')
    except BaseException:
        p.update(import_status='error', import_error='Upload interrupted. Import the file again')
        save(folder, p)
        with lock:
            jobs[pid] = dict(status='error', message=p['import_error'])
        raise
    p['import_status'] = 'queued'
    save(folder, p)
    with lock:
        jobs[pid] = dict(status='queued', message='Preparing uploaded video…')
    pool.submit(import_task, pid)
    return p


@app.get('/api/projects/{pid}')
def detail(pid: str):
    folder = project(pid)
    try:
        p = read(folder)
    except (OSError, ValueError, TypeError, AttributeError, KeyError) as exc:
        raise HTTPException(409, 'This project metadata could not be read. Its video files have been preserved. You can keep it for recovery or move it to Recently deleted') from exc
    # Older builds cached fixed-center videos under the Podcast label.
    p['clip_previews']={cid:r for cid,r in p.get('clip_previews',{}).items()
                        if r.get('settings',{}).get('layout')!='podcast' or r.get('settings',{}).get('speaker_shots')}
    with lock:
        fallback = {'status': 'idle', 'message': 'Ready'}
        if p.get('source_ready') is False:
            fallback = {'status': 'error', 'message': p.get('import_error') or 'Import interrupted. Use Retry import to resume.'}
        p['job'] = jobs.get(pid, fallback)
    return p


@app.post('/api/projects/{pid}/analyze')
def analyze(pid: str, options: Analyze):
    if options.maximum < options.minimum:
        raise HTTPException(400, 'Maximum length must be at least minimum length')
    return submit(pid, 'analyze', options)


class LocalAIModel(BaseModel):
    model: str = Field(default='gemma3:12b', min_length=1, max_length=100, pattern=r'^[a-zA-Z0-9_.:/-]+$')
    vision: bool = True


@app.post('/api/local-ai/check')
def local_ai_check(options: LocalAIModel):
    try:
        check_model(options.model, vision=options.vision)
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc
    return {'ready': True, 'message': f'{options.model} is ready locally. No cloud AI or paid API tokens.'}


@app.post('/api/projects/{pid}/repair-playback')
def repair_playback(pid: str):
    return submit(pid, 'repair-playback', None)


class ClipTranscription(BaseModel):
    start: float = Field(ge=0, allow_inf_nan=False)
    end: float = Field(gt=0, allow_inf_nan=False)
    model: str = Field(default='base', pattern='^(tiny|base|small|medium)$')

    @model_validator(mode='after')
    def bounded(self):
        if not 0 < self.end-self.start <= 600:
            raise ValueError('Select a clip up to 600 seconds long')
        return self


@app.post('/api/projects/{pid}/transcribe')
def transcribe_clip(pid: str, options: ClipTranscription):
    folder = project(pid)
    p = read(folder)
    duration = p.get('duration') or duration_of(folder/'source.mp4', ffmpeg())
    if options.end > duration + .05:
        raise HTTPException(400, 'Clip end exceeds the video duration')
    return submit(pid, 'transcribe', options)


@app.get('/api/projects/{pid}/job')
def job_status(pid: str):
    # Polling must not serialize thousands of transcript words every second.
    project(pid)
    with lock:
        job = dict(jobs.get(pid, {'status': 'idle', 'message': 'Ready'}))
    return job


def subtitle_time(seconds, vtt=False):
    milliseconds = max(0, round(seconds*1000))
    h, rest = divmod(milliseconds, 3600000)
    m, rest = divmod(rest, 60000)
    s, ms = divmod(rest, 1000)
    return f'{h:02}:{m:02}:{s:02}{"." if vtt else ","}{ms:03}'


@app.get('/api/projects/{pid}/captions')
def download_captions(pid: str, start: float, end: float, format: Literal['srt', 'vtt', 'txt']='srt', clip_id: str | None=None):
    if not all(math.isfinite(v) for v in (start, end)) or start < 0 or not 0 < end-start <= 600:
        raise HTTPException(400, 'Choose a clip up to 600 seconds long')
    p = read(project(pid))
    settings = {}
    if clip_id:
        if not any(c['id'] == clip_id for c in p.get('clips', [])):
            raise HTTPException(404, 'Clip not found')
        settings = p.get('clip_edits', {}).get(clip_id, {})
    theme = CaptionTheme(**(settings.get('caption_theme') or {}))
    cues = []
    if p.get('words'):
        for phrase in caption_phrases(p['words'], start, end, p.get('word_edits'), theme):
            text = ''.join(('\n' if w.get('line_break') else (' ' if i else '')) + w['text'] for i, w in enumerate(phrase))
            cues.append((phrase[0]['start']-start, phrase[-1]['end']-start, text))
    else:
        for segment in p.get('segments', []):
            a, b = max(start, segment['start']), min(end, segment['end'])
            if b > a:
                cues.append((a-start, b-start, segment['text'].strip()))
    cues = [(a, b, text) for a, b, text in cues if text and round(b*1000) > round(a*1000)]
    if not cues:
        raise HTTPException(409, 'No captions in this range. Transcribe the selected clip first')
    if format == 'txt':
        content = '\n'.join(text.replace('\n', ' ') for _, _, text in cues)+'\n'
    else:
        vtt = format == 'vtt'
        blocks = []
        for i, (a, b, text) in enumerate(cues, 1):
            blocks.append(f'{i}\n{subtitle_time(a, vtt)} --> {subtitle_time(b, vtt)}\n{html.escape(text, quote=False) if vtt else text}')
        content = ('WEBVTT\n\n' if vtt else '') + '\n\n'.join(blocks)+'\n'
    filename = f'captions-{round(start*1000)}-{round(end*1000)}.{format}'
    return Response(content, media_type='text/vtt' if format=='vtt' else 'text/plain',
                    headers={'Content-Disposition': f'attachment; filename="{filename}"', 'Cache-Control': 'no-store'})


@app.get('/api/projects/{pid}/waveform')
def waveform(pid: str, start: float, end: float, points: int = 600):
    """Peak audio levels (0–1) for the trim timeline, computed locally from a short range."""
    import numpy as np
    if not all(math.isfinite(v) for v in (start, end)) or start < 0 or not 0 < end-start <= 1800 or not 50 <= points <= 2000:
        raise HTTPException(400, 'Choose a range up to 30 minutes')
    source = project(pid)/'source.mp4'
    if not source.is_file():
        raise HTTPException(404, 'Video is still importing or is unavailable')
    rate = 2000 if end-start > 300 else 4000
    result = subprocess.run([ffmpeg(), '-v', 'error', '-ss', str(start), '-t', str(end-start), '-i', str(source),
                             '-vn', '-ac', '1', '-ar', str(rate), '-f', 's16le', 'pipe:1'],
                            capture_output=True, timeout=60, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    samples = np.abs(np.frombuffer(result.stdout[:len(result.stdout)//2*2], dtype='<i2').astype(np.float32))
    if result.returncode or samples.size == 0:
        return {'start': start, 'end': end, 'peaks': [0.0]*points}
    buckets = np.array_split(samples, points)
    peaks = np.array([float(b.max()) if b.size else 0.0 for b in buckets])
    scale = float(np.percentile(peaks, 98)) or 1.0
    return {'start': start, 'end': end, 'peaks': [round(min(1.0, v/scale), 3) for v in peaks]}


@app.get('/api/projects/{pid}/clips/{cid}/thumbnail')
def clip_thumbnail(pid: str, cid: str):
    folder = project(pid)
    p = read(folder)
    clip = next((c for c in p.get('clips', []) if c['id'] == cid), None)
    if clip is None:
        raise HTTPException(404, 'Clip not found')
    settings = {**p.get('framing', {}), **clip, **p.get('clip_edits', {}).get(cid, {})}
    options = Framing(**settings)
    source = folder/'source.mp4'
    at = max(0, settings['start'] + min(1, (settings['end']-settings['start'])/2))
    key = hashlib.sha256(json.dumps([source.stat().st_mtime_ns, at, options.model_dump()], sort_keys=True).encode()).hexdigest()[:24]
    cache = folder/'thumbnails'; cache.mkdir(exist_ok=True)
    target = cache/(key+'.jpg')
    with thumbnail_slots:
        if not target.is_file():
            temporary = cache/(uuid.uuid4().hex+'.jpg')
            graph = framing_graph(options, width=270, height=480, time_offset=at).replace('[out]', '[full]')+';[full]scale=270:-2[out]'
            try:
                r = subprocess.run([ffmpeg(), '-v', 'error', '-y', '-threads', '2', '-ss', str(at),
                    '-i', str(source), '-filter_complex', graph, '-filter_complex_threads', '1',
                    '-map', '[out]', '-frames:v', '1', '-threads', '1', '-q:v', '4', str(temporary)],
                    capture_output=True, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0), timeout=30)
                if r.returncode or not temporary.is_file():
                    raise HTTPException(400, 'Thumbnail unavailable')
                temporary.replace(target)
            finally:
                temporary.unlink(missing_ok=True)
    return FileResponse(target, media_type='image/jpeg', headers={'Cache-Control': 'private, max-age=3600'})


@app.post('/api/projects/{pid}/export')
def export(pid: str, options: Export, request: 'Request'=None):
    if options.publication:
        if request is None:raise HTTPException(403,'Approve automatic upload from the app')
        publisher.guard(request)
        accounts=publisher.accounts()
        if any(d.platform not in accounts for d in options.publication.destinations):
            raise HTTPException(400,'Connect all selected publishing accounts first')
    if options.end <= options.start or options.end - options.start > 600:
        raise HTTPException(400, 'Choose a clip between 0 and 600 seconds long')
    if (options.captions or options.headline.strip()) and options.layout == 'original':
        raise HTTPException(400, 'Choose a vertical layout for captions or a headline, or turn them off')
    p = read(project(pid))
    duration = p.get('duration') or duration_of(project(pid)/'source.mp4', ffmpeg())
    if options.end > duration + .05:
        raise HTTPException(400, 'Clip end exceeds the video duration')
    return submit(pid, 'export', options)


@app.post('/api/projects/{pid}/preview-clip')
def rendered_clip_preview(pid: str, options: Export):
    folder=project(pid); p=read(folder)
    if not options.clip_id or not any(c['id']==options.clip_id for c in p.get('clips', [])):
        raise HTTPException(400, 'Save or select a clip before creating its preview')
    if not 0 < options.end-options.start <= 600:
        raise HTTPException(400, 'Choose a clip up to 600 seconds long')
    if options.layout == 'original' and (options.captions or options.headline.strip()):
        raise HTTPException(400, 'Choose vertical framing for captions or headlines')
    duration=p.get('duration') or duration_of(folder/'source.mp4', ffmpeg())
    if options.end > duration+.05:
        raise HTTPException(400, 'Clip end exceeds the video duration')
    cached=p.get('clip_previews', {}).get(options.clip_id)
    needs_tracking=options.layout=='podcast' and not options.speaker_shots
    if not needs_tracking and cached and cached.get('key')==preview_key(p, options) and (folder/cached['file']).is_file():
        return {'file':cached['file']}
    return submit(pid, 'preview', options)


def export_filename(p, name):
    """Readable download name for a finished export, e.g. 'Best-moment.mp4'."""
    title = (p.get('export_details', {}).get(name, {}).get('settings', {}).get('title') or '').strip()
    title = title or (p.get('name') or 'clip').strip()
    safe = re.sub(r'[^\w\- ]+', '', title, flags=re.UNICODE).strip()
    safe = re.sub(r'\s+', '-', safe)[:80].strip('-') or 'clip'
    return f'{safe}-{Path(name).stem[:6]}.mp4'


@app.get('/media/{pid}/{name}')
def media(pid: str, name: str, download: bool = False):
    folder = project(pid)
    p = read(folder) if name != 'source.mp4' or download else None
    if name != 'source.mp4':
        allowed=p.get('exports', [])+[v['file'] for v in p.get('clip_previews', {}).values()]
        if name not in allowed:
            raise HTTPException(404)
    if download and name not in p.get('exports', []):
        raise HTTPException(404, 'Only finished exports can be downloaded')
    if not (folder / name).is_file():
        raise HTTPException(404, 'Video is still importing or is unavailable')
    if download:
        return FileResponse(folder / name, media_type='video/mp4', filename=export_filename(p, name))
    return FileResponse(folder / name, media_type='video/mp4')


publisher=Publishing(DATA,project)
app.include_router(publishing_router(publisher))
