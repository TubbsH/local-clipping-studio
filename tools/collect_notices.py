"""Collect installed runtime dependency metadata and available license texts.

This is a build input inventory, not a complete audit of every bundled native library.
"""
import importlib.metadata as metadata
import json
import os
from pathlib import Path
from packaging.requirements import Requirement
from packaging.utils import canonicalize_name

ROOT = Path(__file__).resolve().parents[1]
ROOTS = ['fastapi', 'uvicorn', 'python-multipart', 'faster-whisper', 'imageio-ffmpeg', 'av',
         'yt-dlp[default]', 'Pillow', 'mediapipe', 'opencv-contrib-python', 'httpx', 'pywebview', 'onnxruntime']


def collect():
    closed_release=bool(os.environ.get('LOCAL_CLIP_RELEASE_MEDIA'))
    queue = [Requirement(name) for name in ROOTS if not (closed_release and name=='imageio-ffmpeg')]
    seen, packages, texts = set(), {}, []
    while queue:
        req = queue.pop()
        key = (canonicalize_name(req.name), tuple(sorted(req.extras)))
        if key in seen:
            continue
        seen.add(key)
        try:
            dist = metadata.distribution(req.name)
        except metadata.PackageNotFoundError:
            continue
        name = dist.metadata['Name']
        for value in dist.requires or []:
            dependency = Requirement(value)
            if not dependency.marker or any(dependency.marker.evaluate({'extra': extra}) for extra in (['']+list(req.extras))):
                queue.append(dependency)
        if name in packages:
            continue
        license_name = dist.metadata.get('License-Expression') or dist.metadata.get('License') or 'NOASSERTION'
        if len(license_name) > 180:
            license_name = 'Full license text in notices'
        packages[name] = {'name': name, 'version': dist.version, 'declared_license': license_name}
        parts = []
        for file in dist.files or []:
            lower = Path(str(file)).name.lower()
            if not any(token in lower for token in ('license', 'licence', 'copying', 'notice')):
                continue
            path = Path(dist.locate_file(file))
            if path.is_file() and path.stat().st_size < 1_000_000 and path.suffix.lower() not in ('.py', '.pyc', '.so', '.dll'):
                parts.append(f'--- {Path(str(file)).name} ---\n'+path.read_text(encoding='utf-8', errors='replace'))
        if not parts:
            parts.append(dist.metadata.get('License') or 'No license text was present in this installed distribution. Review upstream before release.')
        texts.append(f'\n\n{name} {dist.version}\n'+('='*55)+'\n'+'\n\n'.join(parts))
    prefix = ('Local Clipping Studio — Third-party notices\n\n'
              'Generated from installed runtime dependencies. Native libraries and model terms also require review.\n'
              'This inventory does not certify commercial distribution compliance. See the release checklist.\n'
              'The application commercial license, publisher identity and support terms are not finalized in this preview.\n')
    for name in ('README.md', 'YUNET-LICENSE.txt', 'virality_predictor/LICENSE', 'virality_predictor/provenance.json'):
        path = ROOT/'assets'/name
        if path.is_file():
            texts.append('\n\nAsset notice: '+name+'\n'+path.read_text(encoding='utf-8'))
    texts.append('\n\nOptional Gemma model: downloaded separately by users through Ollama.\n'
                 'Gemma terms: https://ai.google.dev/gemma/terms\n'
                 'Ollama: https://github.com/ollama/ollama/blob/main/LICENSE\n'
                 'FFmpeg licensing: https://www.ffmpeg.org/legal.html\n'
                 + ('This candidate selects a separately screened shared media runtime; see assets/legal/media-runtime-audit.json. '
                    if closed_release else 'The development imageio-ffmpeg Windows binary enables GPL/version3 components. ')
                 + 'Corresponding-source and native dependency obligations require review before public distribution.\n')
    (ROOT/'static'/'third-party-notices.txt').write_text(prefix+''.join(texts), encoding='utf-8')
    target = ROOT/'assets'/'legal'
    target.mkdir(exist_ok=True)
    inventory = {'scope': 'Installed runtime dependency build inputs; not a complete binary SBOM',
                 'packages': sorted(packages.values(), key=lambda p:p['name'].lower()),
                 'review_required': ['FFmpeg/PyAV native libraries and corresponding source',
                     'Face model redistribution terms', 'Optional downloaded model terms',
                     'Vendor Python and .NET runtimes', 'Publisher EULA and privacy/support terms']}
    (target/'dependency-inventory.json').write_text(json.dumps(inventory, indent=2), encoding='utf-8')
    print(f'Collected notices for {len(packages)} installed runtime dependencies.')


if __name__ == '__main__':
    collect()
