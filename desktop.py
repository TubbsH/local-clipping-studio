"""Native Windows launcher. Runs a private loopback server for its own window."""
import argparse
import ctypes
import json
import logging
import os
from pathlib import Path
import socket
import subprocess
import sys
import threading
import time
import urllib.request


def data_directory():
    if os.environ.get('LOCAL_CLIP_DATA'):
        return Path(os.environ['LOCAL_CLIP_DATA']).expanduser().resolve()
    if not getattr(sys, 'frozen', False):
        return Path(__file__).resolve().parent / 'data'
    config = Path(sys.executable).parent / 'desktop-config.json'
    if config.is_file():
        configured = Path(json.loads(config.read_text(encoding='utf-8-sig'))['data_directory'])
        if configured.is_dir():
            return configured.resolve()
    return Path(os.environ.get('LOCALAPPDATA', str(Path.home()))) / 'LocalClipStudio' / 'data'


def unblock_bundle(root):
    """Remove the "downloaded from the internet" mark from bundled libraries.

    Unzipping a downloaded release with Explorer tags every file with a
    Zone.Identifier stream; .NET then refuses to load Python.Runtime.dll and
    the window cannot open. Only this app's own .dll/.exe files are touched.
    """
    cleared = 0
    for folder, _, names in os.walk(root):
        for name in names:
            if name.lower().endswith(('.dll', '.exe')):
                try:
                    os.remove(os.path.join(folder, name) + ':Zone.Identifier')
                    cleared += 1
                except OSError:
                    pass  # Not tagged, or the volume has no alternate streams.
    return cleared


def launch(self_test=False):
    if getattr(sys, 'frozen', False) and sys.platform == 'win32':
        unblock_bundle(Path(sys.executable).parent)
    data = data_directory()
    data.mkdir(parents=True, exist_ok=True)
    os.environ['LOCAL_CLIP_DATA'] = str(data)
    log_file = data / 'desktop.log'
    logging.basicConfig(filename=log_file, level=logging.INFO,
                        format='%(asctime)s %(levelname)s %(message)s', force=True)
    # Windowless bundles have no console streams. Libraries still expect them.
    if sys.stdout is None:
        sys.stdout = open(log_file, 'a', encoding='utf-8')
    if sys.stderr is None:
        sys.stderr = sys.stdout
    import app
    import uvicorn
    # Keep only one desktop process on a project's data to avoid lost updates.
    import msvcrt
    lock_file = open(data / 'desktop.lock', 'a+b')
    try:
        # Reading a byte already locked by another Windows process raises before
        # the useful "already open" message. Inspect size without reading it.
        if os.fstat(lock_file.fileno()).st_size == 0:
            lock_file.write(b'0'); lock_file.flush()
        lock_file.seek(0)
        msvcrt.locking(lock_file.fileno(), msvcrt.LK_NBLCK, 1)
    except OSError:
        lock_file.close()
        raise RuntimeError('Local Clipping Studio is already open for this library. Switch to its existing window.')
    listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    listener.bind(('127.0.0.1', 0))
    listener.listen(128)
    port = listener.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(app.app, host='127.0.0.1', port=port,
                                         log_config=None, access_log=False))
    worker = threading.Thread(target=server.run, kwargs={'sockets':[listener]}, daemon=True)
    worker.start()
    url = f'http://127.0.0.1:{port}'
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        for _ in range(150):
            if not worker.is_alive():
                raise RuntimeError('The local processing server did not start. See desktop.log.')
            try:
                with opener.open(url + '/api/projects', timeout=.5) as response:
                    json.load(response)
                break
            except OSError:
                time.sleep(.1)
        else:
            raise RuntimeError('Local server startup timed out. See desktop.log.')
        if self_test:
            import webview
            import webview.platforms.winforms  # Loads .NET + Python.Runtime.dll like a real launch.
            from faster_whisper import WhisperModel
            from caption_design import CaptionTheme, text_width
            from yt_dlp import YoutubeDL
            import yt_dlp_ejs
            ffmpeg = subprocess.run([app.ffmpeg(), '-version'],capture_output=True,text=True,
                                    creationflags=subprocess.CREATE_NO_WINDOW)
            if ffmpeg.returncode:
                raise RuntimeError('Bundled FFmpeg failed')
            assert text_width('Desktop captions',CaptionTheme()) > 0
            from podcast import create_landmarker, model_path
            import mediapipe as mp
            import cv2
            import numpy as np
            with create_landmarker(1) as detector:
                detector.detect(mp.Image(image_format=mp.ImageFormat.SRGB,data=np.zeros((128,128,3),dtype=np.uint8)))
            face_detector=cv2.FaceDetectorYN.create(str(model_path().parent/'face_detection_yunet.onnx'),'',(128,128),.6,.3,5000)
            face_detector.detect(np.zeros((128,128,3),dtype=np.uint8))
            # Verify the native transcription libraries and an existing cached model.
            model_path = data / 'models-local/base'
            model_loaded = False
            if (model_path / 'model.bin').is_file():
                model = WhisperModel(str(model_path),device='cpu',compute_type='int8',local_files_only=True)
                import numpy as np
                segments, _ = model.transcribe(np.zeros(16000, dtype=np.float32), language='en', vad_filter=True)
                list(segments)
                model_loaded = True
                del model
            report = dict(ok=True, data_directory=str(data), url=url, ffmpeg=True,
                          speech_import=True, cached_model_loaded=model_loaded, caption_fonts=True,
                          downloader=True, desktop_window_library=True, podcast_engine=True)
            destination = (Path(sys.executable).parent if getattr(sys,'frozen',False) else Path(__file__).parent) / 'desktop-self-test.json'
            destination.write_text(json.dumps(report,indent=2),encoding='utf-8')
            logging.info('Desktop self-test passed: %s', report)
            return
        import webview
        webview.settings['ALLOW_DOWNLOADS'] = True
        window = webview.create_window('Local Clipping Studio',url,width=1400,height=940,
                                       min_size=(360,560),background_color=('#171719' if app.ui_preferences()['theme']=='dark' else '#f5f6f8'))
        from desktop_lifecycle import CloseController
        def is_busy():
            from studio import setup_busy
            with app.lock:
                return any(j.get('status') in ('running','queued') for j in app.jobs.values()) or app.publisher.busy() or setup_busy()
        def notify_busy():
            ctypes.windll.user32.MessageBoxW(None,'A video or upload is still processing. Wait for it to finish, then close the app. The window will remain responsive.','Local Clipping Studio',0x40)
        close_controller = CloseController(window, is_busy, notify_busy)
        window.events.closing += close_controller.on_closing
        webview.start(gui='edgechromium',private_mode=False,
                      storage_path=str(data / 'desktop-profile'),debug=False)
    finally:
        server.should_exit = True
        worker.join(timeout=8)
        listener.close()
        lock_file.seek(0)
        msvcrt.locking(lock_file.fileno(),msvcrt.LK_UNLCK,1)
        lock_file.close()


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--self-test', action='store_true')
    args = parser.parse_args()
    try:
        launch(args.self_test)
    except Exception as error:
        logging.exception('Desktop startup failed')
        if sys.platform == 'win32' and not args.self_test:
            ctypes.windll.user32.MessageBoxW(None,str(error)+'\n\nSee desktop.log in your data folder for details.','Local Clipping Studio',0x10)
        if getattr(sys,'frozen',False):
            # A partially initialized native ML library may leave non-daemon threads.
            logging.shutdown()
            os._exit(1)
        raise
