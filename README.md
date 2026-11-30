# Local Clipping Studio

**A free, open-source clip maker that runs entirely on your own PC.** Turn long streams, podcasts and gameplay recordings into captioned vertical clips for TikTok, Reels and Shorts — no subscription, no upload to a cloud service, no AI credits.

![Clip editor](docs/clip-editor.png)

## Download

Grab the latest Windows build from the [**Releases page**](https://github.com/TubbsH/local-clipping-studio/releases/latest), unzip it, and run `Local Clipping Studio.exe`. Python and FFmpeg are bundled.

> Windows may show a SmartScreen warning because the app isn't code-signed. Click **More info → Run anyway**.

Requires Windows 10/11 (64-bit) and Microsoft Edge WebView2 (already installed on most PCs).

## Features

- **Import** MP4, MOV, MKV, WebM, AVI or M4V files, or paste a YouTube / Twitch link (videos, Shorts, VODs, clips).
- **Smart AI clip finding**: the whole video is transcribed locally, then a local AI model ([Ollama](https://ollama.com), `gemma3:12b` by default) reads the transcript and picks self-contained moments with a strong hook and payoff, cut at sentence boundaries, titled and ranked with its reasoning. A 17-minute video takes about a minute on an RTX 4070.
- Other discovery modes: a quick no-AI audio-activity scan, a virality benchmark score, and a frame-based local AI review.
- **Local transcription** with [faster-whisper](https://github.com/SYSTRAN/faster-whisper). Only the clips you choose are transcribed.
- **Word-level captions**: click any word to fix it, choose phrase or karaoke style, and customize font, size, colors, outline, shadow and background.
- **Framing layouts**: fill, blurred fit, facecam + gameplay stack, **automatic webcam detection**, and **podcast speaker-follow** that pans to whoever is talking.
- **Live editor**: a 9:16 preview that shows framing, captions and headline instantly as you change them, a zoomed trim timeline with audio waveform and draggable handles (snaps to words; I/O/Space shortcuts), automatic saving, and one-click **Export & download**.
- **SRT / VTT / text** caption downloads.
- Optional **TikTok / Instagram publishing** with your own developer access.
- Project search, rename, recently-deleted with restore, and light / dark themes.

Speaker-follow, webcam detection and AI scores are best-effort. Review results before posting.

## Privacy

Editing, transcription, face framing, previews and exports all run locally. The app has no analytics and no automatic uploads. It uses the internet only for the one-time speech-model download, link imports, and publishing you start yourself. Projects are stored in `%LOCALAPPDATA%\LocalClipStudio\data`.

## Run from source

Requires Windows and Python 3.12 or 3.13.

```powershell
git clone https://github.com/TubbsH/local-clipping-studio.git
cd local-clipping-studio
.\start.ps1 -Setup      # first run: create .venv, install dependencies, start the app
```

After setup, `.\start.ps1` serves the browser version at http://127.0.0.1:8765 and `.\start-desktop.ps1` opens the native desktop window.

Don't run the browser and desktop versions against the same library at the same time.

### Tests

```powershell
New-Item -ItemType Directory -Force tests/runtime-temp | Out-Null
$env:TEMP = (Resolve-Path tests/runtime-temp).Path; $env:TMP = $env:TEMP
.venv/Scripts/python.exe -m unittest discover -s tests
```

### Build the Windows app

```powershell
.\build-desktop.ps1 -OutputDirectory dist-release -CustomerBuild
.venv/Scripts/python.exe tools/stage_customer_build.py "dist-release/Local Clipping Studio" "release-staging/Local Clipping Studio"
```

`-CustomerBuild` leaves out your personal library path; the staging script copies the build without any projects, logs, models or credentials and writes a `SHA256SUMS.txt`.

## How the virality score works

The benchmark uses the published linear coefficients from [`123angmish/ai-virality-predictor`](https://github.com/123angmish/ai-virality-predictor) (MIT), pinned at `89a56f1`. That model was trained on synthetic data, so the score is a rough editorial signal, not a prediction of real-world views. Details are in `assets/virality_predictor`.

## License

[MIT](LICENSE) © 2026 Tubl. Bundled third-party components (FFmpeg, Python, Whisper models, MediaPipe, YuNet and others) keep their own licenses — see [`static/third-party-notices.txt`](static/third-party-notices.txt) and `assets/`.

Local Clipping Studio is independent software and is not affiliated with OpusClip or any other clipping service.
