"""Prepare newly uploaded video for the embedded browser without changing originals."""
import subprocess
import threading
from media_runtime import hardware_h264, import_encoder_args, video_encoder_args


def run_with_progress(command, duration, progress, label):
    """Run FFmpeg, reporting "<label> NN%" from its -progress output. Returns (code, stderr)."""
    command = [command[0], '-nostats', '-progress', 'pipe:1', *command[1:]]
    process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                               creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    errors = []
    drain = threading.Thread(target=lambda: errors.append(process.stderr.read()), daemon=True)
    drain.start()
    shown = -1
    for line in process.stdout:
        key, _, value = line.strip().partition('=')
        if key == 'out_time_us' and duration and value.isdigit():
            percent = min(99, int(int(value) / 1e6 / duration * 100))
            if percent != shown:
                shown = percent
                progress(f'{label} {percent}%')
    code = process.wait()
    drain.join(timeout=5)
    return code, ''.join(errors)


def prepare_video(source, target, ffmpeg, progress):
    import av
    try:
        with av.open(str(source)) as media:
            video = next(iter(media.streams.video), None)
            if video is None:
                raise ValueError('Choose a file containing a video track')
            audio = next(iter(media.streams.audio), None)
            copy_video = video.codec_context.name == 'h264' and video.codec_context.format is not None and video.codec_context.format.name == 'yuv420p'
            copy_audio = audio is None or audio.codec_context.name == 'aac'
            duration = float(media.duration / av.time_base) if media.duration else None
            width, height = video.width, video.height
    except av.error.FFmpegError as exc:
        raise ValueError('This video could not be read. Try a different file or export it as MP4') from exc
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError('This video could not be read. Try a different file or export it as MP4') from exc
    label = 'Preparing playable MP4…' if copy_video else 'Converting video for the player…'
    progress(label)
    temporary = target.with_name('preparing.mp4')
    def build(video_args):
        command = [ffmpeg, '-v', 'error', '-y', '-i', str(source), '-map', '0:v:0', '-map', '0:a:0?']
        command += video_args
        command += ['-c:a', 'copy'] if copy_audio else ['-c:a', 'aac']
        return command + ['-movflags', '+faststart', str(temporary)]
    try:
        if copy_video:
            code, _ = run_with_progress(build(['-c:v', 'copy']), duration, progress, label)
        else:
            gpu = hardware_h264(ffmpeg)
            code, _ = run_with_progress(build(import_encoder_args(ffmpeg)), duration, progress,
                                        label.replace('…', ' (GPU)…') if gpu else label)
            if code and gpu:  # A driver hiccup shouldn't fail the import: retry on the CPU.
                temporary.unlink(missing_ok=True)
                code, _ = run_with_progress(build(video_encoder_args(ffmpeg, preset='veryfast')), duration, progress, label)
        if code or not temporary.is_file():
            raise ValueError('Could not prepare this video. Your uploaded file is retained; you can retry the import')
        temporary.replace(target)
    finally:
        temporary.unlink(missing_ok=True)
    return dict(duration=duration, width=width, height=height, source_ready=True)
