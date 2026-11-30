"""Technical screen only; no automatic legal clearance of native libraries."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys


def screen_configuration(configuration):
    return [flag for flag in ('--enable-gpl', '--enable-nonfree', '--enable-libx264',
                              '--enable-libx265', '--enable-libxvid') if flag in configuration]


def audit(ffmpeg, decoder_required=True):
    result = subprocess.run([str(ffmpeg), '-version'], capture_output=True, text=True, timeout=20,
                            creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    if result.returncode:
        raise RuntimeError('The selected FFmpeg could not run')
    text = result.stdout+result.stderr
    issues = []
    forbidden = screen_configuration(text)
    if forbidden:
        issues.append({'component':'ffmpeg','forbidden_build_flags':forbidden})
    metadata, decoder_dlls = {}, []
    if decoder_required:
        try:
            import av
            from av._core import library_meta
            metadata = library_meta
            for name, info in metadata.items():
                flags = screen_configuration(info.get('configuration',''))
                if flags or 'LGPL' not in info.get('license',''):
                    issues.append({'component':name,'license':info.get('license'),'forbidden_build_flags':flags})
            dll_root = Path(av.__file__).resolve().parent.parent/'av.libs'
            decoder_dlls = sorted(p.name for p in dll_root.glob('*.dll'))
            forbidden_dlls = [name for name in decoder_dlls if any(token in name.lower() for token in ('x264','x265','xvid'))]
            if forbidden_dlls:
                issues.append({'component':'decoder_shared_libraries','forbidden_dlls':forbidden_dlls})
        except ImportError:
            if decoder_required:
                issues.append({'component':'decoder','issue':'Rebuilt PyAV is not installed in this build environment'})
    binary = Path(ffmpeg)
    with binary.open('rb') as stream:
        digest = hashlib.file_digest(stream,'sha256').hexdigest()
    return {'closed_source_media_screen_passed':not issues,'ffmpeg_version':text.splitlines()[0],
            'ffmpeg_sha256':digest,'ffmpeg_configuration':text,'decoder_libraries':metadata,
            'decoder_dlls':decoder_dlls,'issues':issues,
            'scope':'Technical GPL/nonfree indicator screen. Redistribution, corresponding source, relinking, patents and other licenses still require review.'}


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--ffmpeg',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True);parser.add_argument('--cli-only',action='store_true')
    args=parser.parse_args();report=audit(args.ffmpeg,not args.cli_only)
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(report,indent=2),encoding='utf-8')
    print(json.dumps({'passed':report['closed_source_media_screen_passed'],'issues':report['issues']},indent=2))
    sys.exit(0 if report['closed_source_media_screen_passed'] else 2)
