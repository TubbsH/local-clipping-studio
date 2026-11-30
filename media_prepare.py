"""Prepare newly uploaded video for the embedded browser without changing originals."""
import subprocess
from media_runtime import video_encoder_args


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
    progress('Preparing playable MP4…' if copy_video else 'Converting video for the player. Large files can take a while…')
    temporary = target.with_name('preparing.mp4')
    command = [ffmpeg, '-v', 'error', '-y', '-i', str(source), '-map', '0:v:0', '-map', '0:a:0?']
    command += ['-c:v', 'copy'] if copy_video else video_encoder_args(ffmpeg, preset='fast')+['-threads', '4']
    command += ['-c:a', 'copy'] if copy_audio else ['-c:a', 'aac']
    command += ['-movflags', '+faststart', str(temporary)]
    try:
        result = subprocess.run(command, capture_output=True, text=True,
                                creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        if result.returncode or not temporary.is_file():
            raise ValueError('Could not prepare this video. Your uploaded file is retained; you can retry the import')
        temporary.replace(target)
    finally:
        temporary.unlink(missing_ok=True)
    return dict(duration=duration, width=width, height=height, source_ready=True)
