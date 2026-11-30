"""Customer setup and diagnostics without exporting project content or credentials."""
import json
import os
import platform
import shutil
import threading
from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, Field

from product import NAME, VERSION, CHANNEL, DEVELOPER

router = APIRouter(prefix='/api/studio')
_lock = threading.Lock()
_download = {'status': 'idle', 'message': 'Choose a speech model to prepare offline captions.'}


def backend():
    import app
    return app


def cached_model(data, name):
    local = data/'models-local'/name
    if (local/'model.bin').is_file() and (local/'config.json').is_file():
        return True
    snapshots = data/'models'/f'models--Systran--faster-whisper-{name}'/'snapshots'
    return any((p/'model.bin').is_file() and (p/'config.json').is_file()
               for p in snapshots.iterdir()) if snapshots.is_dir() else False


def setup_busy():
    with _lock:
        return _download['status'] in ('queued', 'running')


@router.get('')
def studio_status():
    app = backend()
    try:
        dismissed = json.loads((app.DATA/'studio-settings.json').read_text())['welcome_dismissed'] is True
    except (OSError, ValueError, KeyError, TypeError):
        dismissed = False
    free = round(shutil.disk_usage(app.DATA).free/1024**3, 1)
    with _lock:
        download = dict(_download)
    return {'name': NAME, 'version': VERSION, 'channel': CHANNEL, 'developer': DEVELOPER,
            'welcome_dismissed': dismissed, 'free_gb': free,
            'speech_models': {name: cached_model(app.DATA, name) for name in ('tiny', 'base', 'small', 'medium')},
            'download': download, 'renderer_found': Path(app.ffmpeg()).is_file()}


class Welcome(BaseModel):
    dismissed: bool


@router.post('/welcome')
def welcome(options: Welcome):
    target = backend().DATA/'studio-settings.json'
    temporary = target.with_suffix('.tmp')
    try:
        with _lock:
            temporary.write_text(json.dumps({'welcome_dismissed': options.dismissed}), encoding='utf-8')
            temporary.replace(target)
    except OSError as exc:
        raise HTTPException(503, 'Could not save setup preference. Your projects are unchanged.') from exc
    return {'ok': True}


class ModelDownload(BaseModel):
    model: str = Field(default='base', pattern='^(tiny|base|small|medium)$')


def prepare_model(name):
    def progress(message):
        with _lock:
            _download.update(status='running', model=name, message=message)
    try:
        progress('Preparing local speech model. Keep the app open…')
        backend().speech_model(name, progress)
        with _lock:
            _download.update(status='done', model=name, message=f'{name.capitalize()} is ready for offline captions.')
    except Exception:
        with _lock:
            _download.update(status='error', model=name,
                message='Speech model setup failed. Check your connection and free disk space, then retry. Videos were not uploaded.')


@router.post('/models')
def download_model(options: ModelDownload):
    with _lock:
        if _download['status'] in ('queued', 'running'):
            raise HTTPException(409, 'A speech model is already being prepared.')
        _download.update(status='queued', model=options.model, message='Queued local speech model setup…')
    try:
        backend().pool.submit(prepare_model, options.model)
    except RuntimeError as exc:
        with _lock:
            _download.update(status='error', message='The app is closing. Reopen it to prepare a model.')
        raise HTTPException(503, 'The app is closing. Reopen it to prepare a model.') from exc
    return {'ok': True}


@router.get('/diagnostics')
def diagnostics():
    status = studio_status()
    report = {key: status[key] for key in ('name', 'version', 'channel', 'free_gb', 'speech_models', 'renderer_found')}
    report.update(os=platform.system(), os_release=platform.release(), python=platform.python_version(),
                  cpu_threads=os.cpu_count(), privacy='No project names, paths, transcripts, URLs, tokens or logs included.')
    return Response(json.dumps(report, indent=2), media_type='application/json',
                    headers={'Content-Disposition': 'attachment; filename="local-clip-studio-diagnostics.json"',
                             'Cache-Control': 'no-store'})
