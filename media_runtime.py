"""Select a media runtime without silently adding GPL encoders to a closed build."""
import json
import os
from pathlib import Path
import re
import subprocess
from functools import lru_cache

ROOT = Path(__file__).resolve().parent


def bundled_media():
    candidate = ROOT/'media'/'bin'/'ffmpeg.exe'
    return candidate if candidate.is_file() else None


def closed_profile():
    manifest = ROOT/'media'/'runtime.json'
    if manifest.is_file():
        return json.loads(manifest.read_text(encoding='utf-8-sig')).get('profile') == 'closed_source'
    return False


def ffmpeg_binary():
    override = os.environ.get('LOCAL_CLIP_FFMPEG')
    if override:
        return override
    candidate = bundled_media()
    if candidate:
        return str(candidate)
    if closed_profile():
        raise RuntimeError('The verified media runtime is missing. Reinstall this release build.')
    import imageio_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()


@lru_cache(maxsize=8)
def encoders(binary):
    result = subprocess.run([binary, '-hide_banner', '-encoders'], capture_output=True, text=True,
        timeout=20, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    if result.returncode:
        raise RuntimeError('Could not inspect the media encoder. Reinstall this build.')
    return set(re.findall(r'^\s*V[.A-Z]{5}\s+(\S+)', result.stdout, re.MULTILINE))


def video_encoder_args(binary, preview=False, preset=None):
    available = encoders(binary)
    if not closed_profile() and 'libx264' in available:
        return ['-c:v', 'libx264', '-preset', preset or ('ultrafast' if preview else 'veryfast'),
                '-crf', '27' if preview else '21', '-pix_fmt', 'yuv420p']
    bitrate = '1200k' if preview else '8000k'
    if 'libopenh264' in available:
        return ['-c:v', 'libopenh264', '-b:v', bitrate, '-pix_fmt', 'yuv420p']
    if 'h264_mf' in available:
        return ['-c:v', 'h264_mf', '-b:v', bitrate, '-pix_fmt', 'nv12']
    raise RuntimeError('This media build has no supported H.264 software encoder. '
                       'Install the verified media runtime; no GPL encoder fallback was used.')
