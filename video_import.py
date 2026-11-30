"""YouTube/Twitch imports using yt-dlp; imported media is normalized locally."""
import re
import shutil
import sys
from pathlib import Path
from urllib.parse import urlsplit, parse_qs

from media_prepare import prepare_video


def canonical_video_url(value):
    parsed=urlsplit(value.strip())
    if parsed.scheme not in ('https','http') or parsed.username or parsed.password or parsed.port not in (None,80,443):
        raise ValueError('Use a normal YouTube or Twitch video URL')
    host=(parsed.hostname or '').lower()
    path=parsed.path.rstrip('/')
    video=None
    if host=='youtu.be':
        video=path.lstrip('/')
    elif host in ('youtube.com','www.youtube.com','m.youtube.com'):
        if path=='/watch': video=parse_qs(parsed.query).get('v',[''])[0]
        else:
            match=re.fullmatch(r'/(?:shorts|live|embed)/([\w-]{11})',path)
            if match: video=match.group(1)
    if video and re.fullmatch(r'[A-Za-z0-9_-]{11}',video):
        return 'https://www.youtube.com/watch?v='+video
    if host in ('twitch.tv','www.twitch.tv','m.twitch.tv'):
        if re.fullmatch(r'/videos/\d+',path): return 'https://www.twitch.tv'+path
        if re.fullmatch(r'/[A-Za-z0-9_]+/clip/[A-Za-z0-9_-]+',path): return 'https://www.twitch.tv'+path
    if host=='clips.twitch.tv' and re.fullmatch(r'/[A-Za-z0-9_-]+',path):
        return 'https://clips.twitch.tv'+path
    raise ValueError('Paste a YouTube video/Short, Twitch VOD, or Twitch clip link. Channel pages, playlists, and live broadcasts are not supported.')


def reject_live(info, *, incomplete=False):
    if info.get('is_live') or info.get('live_status') in ('is_live','is_upcoming'):
        return 'Live broadcasts are not supported. Use a completed video, VOD, or clip.'
    return None


def download_video(url, folder, quality, progress, ffmpeg_path):
    from yt_dlp import YoutubeDL
    def hook(data):
        if data.get('status')=='downloading':
            downloaded=data.get('downloaded_bytes',0)
            total=data.get('total_bytes') or data.get('total_bytes_estimate')
            if total: progress(f'Downloading video… {min(100,100*downloaded/total):.0f}%')
            else: progress(f'Downloading video… {downloaded/1024/1024:.1f} MB')
        elif data.get('status')=='finished': progress('Download received. Preparing local video…')
    class Logger:
        def debug(self, message): pass
        def warning(self, message): pass
        def error(self, message): pass
    node=shutil.which('node')
    if getattr(sys,'frozen',False):
        bundled=Path(sys._MEIPASS)/'runtime/node.exe'
        if bundled.is_file(): node=str(bundled)
    # Prefer H.264 + AAC at the chosen resolution: those only need repackaging into MP4
    # (seconds), while AV1/VP9 must be fully re-encoded (minutes). Falls back to any codec.
    options=dict(format=f'bv*[height<={quality}]+ba/b[height<={quality}]/b',
                 format_sort=[f'res:{quality}','fps','vcodec:h264','acodec:aac'],
                 outtmpl=str(folder/'download.%(ext)s'),noplaylist=True,
                 merge_output_format='mkv',ffmpeg_location=ffmpeg_path,
                 progress_hooks=[hook],match_filter=reject_live,
                 quiet=True,no_warnings=True,logger=Logger(),socket_timeout=25,
                 retries=3,fragment_retries=3,concurrent_fragment_downloads=2,
                 js_runtimes={'node':{'path':node}} if node else {})
    progress('Resolving video link…')
    with YoutubeDL(options) as downloader:
        info=downloader.extract_info(url,download=True)
        if not info or info.get('_type') in ('playlist','multi_video'):
            raise ValueError('No single downloadable video was found at this link')
        reason=reject_live(info)
        if reason: raise ValueError(reason)
        candidates=[folder/f'download.{ext}' for ext in ('mkv','mp4','webm','mov','flv','ts')]
        source=next((p for p in candidates if p.is_file()),None)
        if not source: raise ValueError('The video download did not produce a media file')
    try:
        prepared=prepare_video(source,folder/'source.mp4',ffmpeg_path,progress)
    except ValueError as exc:
        raise ValueError('Video downloaded, but conversion failed. Retry the import.') from exc
    # Remove only the media file created by this downloader after conversion succeeded.
    source.unlink()
    return {'name':info.get('title') or 'Imported video','duration':prepared.get('duration') or info.get('duration'),
            'uploader':info.get('uploader'),'platform':info.get('extractor_key')}
