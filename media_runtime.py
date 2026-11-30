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


# GPU H.264 encoders, fastest first. Each is probed once: a build can list an
# encoder whose driver/GPU is missing on this PC.
HARDWARE_H264 = {
    'h264_nvenc': ['-c:v', 'h264_nvenc', '-preset', 'p4', '-rc', 'vbr', '-cq', '23', '-b:v', '0', '-pix_fmt', 'yuv420p'],
    'h264_qsv': ['-c:v', 'h264_qsv', '-global_quality', '23', '-pix_fmt', 'nv12'],
    'h264_amf': ['-c:v', 'h264_amf', '-quality', 'balanced', '-rc', 'cqp', '-qp_i', '21', '-qp_p', '23', '-pix_fmt', 'yuv420p'],
}


@lru_cache(maxsize=8)
def hardware_h264(binary):
    """Name of a working GPU H.264 encoder on this PC, or None."""
    if os.environ.get('LOCAL_CLIP_NO_GPU'):
        return None
    try:
        available = encoders(binary)
    except (OSError, RuntimeError, subprocess.SubprocessError):
        return None
    for name, args in HARDWARE_H264.items():
        if name not in available:
            continue
        try:
            probe = subprocess.run([binary, '-v', 'error', '-f', 'lavfi', '-i', 'color=black:s=256x256:r=30:d=0.2',
                                    *args, '-f', 'null', '-'], capture_output=True, timeout=20,
                                   creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        except (OSError, subprocess.SubprocessError):
            continue
        if probe.returncode == 0:
            return name
    return None


def import_encoder_args(binary):
    """Fast full-length conversion for imports: GPU when available, else quick CPU settings."""
    name = hardware_h264(binary)
    if name:
        return list(HARDWARE_H264[name])
    return video_encoder_args(binary, preset='veryfast')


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
