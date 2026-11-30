# PyInstaller onedir build: models and user videos are kept outside the bundle.
from pathlib import Path
import shutil
import sysconfig
import os
from PyInstaller.utils.hooks import collect_all, collect_data_files, collect_dynamic_libs, collect_submodules
root=Path(SPECPATH).parent
resources=[(str(root/'static'),'static'),(str(root/'assets'),'assets')]
release_media=os.environ.get('LOCAL_CLIP_RELEASE_MEDIA')
closed_release=bool(release_media)
if closed_release:
    media=Path(release_media).resolve()
    if not (media/'runtime.json').is_file() or not (media/'bin/ffmpeg.exe').is_file():raise RuntimeError('Verified release media runtime is incomplete')
    resources += [(str(media/'bin'),'media/bin'),(str(media/'runtime.json'),'media')]
    for notice in media.glob('*'):
        if notice.is_file() and any(word in notice.name.lower() for word in ('license','copying','readme')):resources.append((str(notice),'media'))
# The bundled workspace Python's SSL module loads this companion certificate file.
runtime_ca=Path(sysconfig.get_path('stdlib'))/'codex-rejected-cas.pem'
if runtime_ca.is_file():
    if closed_release:raise RuntimeError('Public release requires a standard Python runtime, not the customized developer runtime')
    resources.append((str(runtime_ca),'.'))
binaries=[]
hidden=['uvicorn.logging','uvicorn.loops.auto','uvicorn.protocols.http.auto','uvicorn.protocols.websockets.auto','uvicorn.lifespan.on','faster_whisper','ctranslate2','huggingface_hub._snapshot_download','huggingface_hub.file_download','huggingface_hub.hf_api','webview.platforms.winforms','webview.platforms.edgechromium','yt_dlp_ejs']
for package in ['yt_dlp','yt_dlp_ejs','faster_whisper','imageio_ffmpeg','tokenizers','clr_loader']:
    if closed_release and package=='imageio_ffmpeg':continue
    data,libs,imports=collect_all(package)
    resources+=data;binaries+=libs;hidden+=imports
binaries+=collect_dynamic_libs('ctranslate2')+collect_dynamic_libs('onnxruntime')
resources+=collect_data_files('certifi')
resources+=collect_data_files('mediapipe')
binaries+=collect_dynamic_libs('mediapipe')
hidden+=['mediapipe.tasks.c','mediapipe.tasks.python.vision.face_landmarker']
node=shutil.which('node')
if node:binaries.append((node,'runtime'))
excluded=['PyQt5','PyQt6','PySide2','PySide6','tkinter','scipy','pandas','torch','tensorflow']
if closed_release:excluded.append('imageio_ffmpeg')
a=Analysis([str(root/'desktop.py')],pathex=[str(root)],binaries=binaries,datas=resources,hiddenimports=list(set(hidden)),excludes=excluded,hooksconfig={'matplotlib':{'backends':['Agg']}},noarchive=False)
if closed_release:
    forbidden=[item for item in a.binaries+a.datas if any(token in str(item[0]).lower() for token in ('libx264','libx265','libxvid','codex-rejected-cas'))]
    if forbidden:raise RuntimeError('Forbidden developer/GPL media files were collected into the closed-source build')
pyz=PYZ(a.pure)
exe=EXE(pyz,a.scripts,[],exclude_binaries=True,name='Local Clipping Studio',debug=False,bootloader_ignore_signals=False,strip=False,upx=False,console=False,icon=str(root/'packaging/app.ico'),version=str(root/'packaging/version-info.txt'))
coll=COLLECT(exe,a.binaries,a.datas,strip=False,upx=False,name='Local Clipping Studio')
