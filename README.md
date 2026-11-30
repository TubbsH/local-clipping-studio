# Local Clipping Studio

A Windows desktop workspace for turning recordings into short clips with local captions, framing, previews and exports. Independent software; no OpusClip services or proprietary code. Current build: **0.5.0-preview.1 — commercial preview**, with unresolved public-release gates documented in [the Steam release plan](release/STEAM_RELEASE_PLAN.md).

## Desktop preview

Open `dist-editor-preview/Local Clipping Studio/Local Clipping Studio.exe`, keeping the complete folder together. Run `Install Local Clipping Studio.cmd` to add Desktop and Start menu shortcuts. This personal preview uses your existing configured library. The renamed product deliberately retains the old `LocalClipStudio` data-folder identifier for upgrade compatibility.

Press **F1** or choose **Help & setup** for first-run guidance, speech model preparation, privacy/storage information, version details, diagnostics and third-party notices. A first-time speech model download requires internet; cached models run offline. Speech processing uses an int8 CPU model; optional Ollama vision review can use supported GPUs. Python is bundled in the desktop build; WebView2 is required.

## Workflow

1. Import MP4, MOV, MKV, WebM, AVI or M4V, or import a supported completed YouTube/Twitch video with internet access. Incompatible local containers/codecs are prepared for playback. Failed imports can be retried.
2. Find moments with the quick audio activity scan, the repository virality benchmark, or the benchmark plus optional local conversation/gameplay review. Only candidate clips are transcribed. A separate selected-range transcription and captioned export also reuse cached coverage.
3. Search/filter/sort clips, preview source ranges and open a clip to trim. Choose original, fill, blurred fit, facecam/gameplay or experimental podcast speaker-follow framing. Speaker estimates can be wrong; review and edit camera points.
4. Correct word captions, customize caption design and headlines, save with Ctrl+S, create a cached styled preview, then export MP4. SRT/VTT/text downloads include saved caption corrections. Exports are limited to ten minutes per clip.
5. Search/rename projects, review export history and use Recently deleted to restore projects. Permanent deletion requires confirmation and frees stored media. The app blocks closing during video, model or publishing jobs and protects unsaved edits.

The benchmark uses the published rounded linear coefficients from `123angmish/ai-virality-predictor`, pinned at `89a56f10895fddce7cb2d4da8159e28ec300d6ad`. Its training data is synthetic. Measured motion, approximate cuts, audio RMS, caption word rate, color and source aspect replace available upstream placeholders. Text coverage is unmeasured; the score uses 0.4 and shows a range varying coverage from 0 to 0.8. That range is not predictive confidence. Scores and AI editorial feedback are separate, are saved analysis snapshots and do not establish viral potential on real audiences. Details and MIT attribution ship in `assets/virality_predictor`.

Optional vision review connects only to loopback Ollama, rejects cloud-backed models and reviews three frames plus transcript text per candidate. Install Ollama separately and run `ollama pull gemma3:4b` to prepare the optional model. It does not identify people or reliably recognize every gameplay event.

Optional social publishing requires the user's own platform developer/account access. Credentials use Windows DPAPI; they are never included in a customer package. Review platform setup in Publishing & setup. Live publishing has not been accepted across all account configurations; do not advertise universal support. Link imports, model downloads and explicit publishing use the internet; editing and cached-model inference stay local. The app itself has no built-in analytics or automatic support uploads.

## Development and validation

Use Python 3.11/3.12 on Windows. `start.ps1 -Setup` prepares source dependencies; `start.ps1` serves the browser version at localhost:8765. `start-desktop.ps1` opens the native window. Do not open browser and desktop builds against the same library concurrently.

```powershell
$env:TEMP=(Resolve-Path tests/runtime-temp).Path
$env:TMP=$env:TEMP
.venv/Scripts/python.exe -m unittest discover -s tests
powershell -ExecutionPolicy Bypass -File build-desktop.ps1
```

The build script collects installed dependency notices and creates the personal preview. `-CustomerBuild` omits the developer data configuration. `tools/stage_customer_build.py` stages a separate customer candidate with hashes and a release audit; see `release/STEAM_RELEASE_PLAN.md`. Customer data defaults to `%LOCALAPPDATA%/LocalClipStudio/data`; a `LOCAL_CLIP_DATA` override takes precedence. No publisher identity, paid activation, Steam ownership checks or Steam publishing actions are configured.

The current bundled FFmpeg enables GPL/version3 components. Native libraries/model terms, corresponding-source obligations, a standard public-shipping runtime, code signing, publisher policies, fresh-PC testing and Steamworks review remain release gates. Do not sell or upload this development preview as a finished retail build. Planning drafts are in `release/`; package staging does not certify legal/security compliance.


## Automatic webcam layout

In Frame your clip, use **Detect webcam & stack clip**. The app saves your clip settings and inspects up to nine frames within that range using the bundled local YuNet face detector and inset-panel edges. A stable, confidently bounded webcam is placed in the upper third of a 9:16 frame; the largest clean gameplay region fills the lower two thirds. It does not transcribe audio or call a cloud model.

Review the automatically rendered frame preview and adjust the existing Facecam / Gameplay source-region fields when needed. Borderless or ambiguous faces offer **Try suggested split** without changing the current layout automatically; save after reviewing. Portrait inputs and clips without a stable inset preserve their existing framing. This detects conventional rectangular inset cameras; unusual overlays, frequent scene changes and avatar cameras may need manual cropping. Changes typed during detection are retained. Saved framing is used for styled previews and MP4 exports.

### Project screens and Recently deleted

Use **+ New project** for video uploads and link imports. Opening a saved project takes you to its separate editing workspace. **Return to project** brings back the current workspace with unsaved edits intact. Processing status stays visible on both screens.

In **Recently deleted**, choose **Delete permanently**, then confirm. Errors remain inside the dialog so you can retry. Windows read-only files are handled automatically; files held open by another program may still need that program closed. Permanent deletion erases the project files and cannot be restored.

### Focused clip editor

Open a clip from **Clips** to edit it. **Trim**, **Framing**, and **Captions** are separate tabs beside the video. Drag start/end sliders, set timestamps from the source player, or open exact timestamps for numeric entry. **Play selected range** checks the trim; **Preview edited clip** saves the current settings and renders the actual framing and captions. **Save changes** saves caption corrections too. Exports have their own view. Advanced crop and typography settings remain available in expandable sections.
