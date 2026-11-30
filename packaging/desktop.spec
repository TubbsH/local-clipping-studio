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
# Always ship Windows' own (newest) Microsoft C++ runtime. PyInstaller resolves these by
# PATH, so an app earlier on PATH (e.g. a Java JDK) can supply an old 14.29 copy; newer
# native libraries such as CTranslate2 then crash in msvcp140 when loading a model.
system32=Path(os.environ.get('SystemRoot',r'C:\Windows'))/'System32'
vc_runtime={'msvcp140.dll','msvcp140_1.dll','msvcp140_2.dll','msvcp140_atomic_wait.dll','msvcp140_codecvt_ids.dll',
            'vcruntime140.dll','vcruntime140_1.dll','concrt140.dll','vccorlib140.dll'}
a.binaries=[(dest,str(system32/Path(dest).name),kind)
            if Path(dest).parent==Path('.') and Path(dest).name.lower() in vc_runtime and (system32/Path(dest).name).is_file()
            else (dest,src,kind) for dest,src,kind in a.binaries]
if closed_release:
    forbidden=[item for item in a.binaries+a.datas if any(token in str(item[0]).lower() for token in ('libx264','libx265','libxvid','codex-rejected-cas'))]
    if forbidden:raise RuntimeError('Forbidden developer/GPL media files were collected into the closed-source build')
pyz=PYZ(a.pure)
exe=EXE(pyz,a.scripts,[],exclude_binaries=True,name='Local Clipping Studio',debug=False,bootloader_ignore_signals=False,strip=False,upx=False,console=False,icon=str(root/'packaging/app.ico'),version=str(root/'packaging/version-info.txt'))
coll=COLLECT(exe,a.binaries,a.datas,strip=False,upx=False,name='Local Clipping Studio')
