# Local Clip Studio

A local-first starting point for the long-video-to-shorts workflow popularized by OpusClip. Independent implementation, with no OpusClip services, credentials, or proprietary code.

## Run on Windows

Use Python 3.11 or 3.12. In PowerShell in this folder:

```powershell
powershell -ExecutionPolicy Bypass -File .\start.ps1 -Setup
```

Open http://127.0.0.1:8765. Subsequent launches: `powershell -ExecutionPolicy Bypass -File .\start.ps1`.

Setup downloads dependencies. First transcription downloads the selected faster-whisper model to `data/models` (portable prepared models use `data/models-local`); cached models can subsequently run offline. Videos, transcripts, and outputs remain in `data/`. The server binds only to localhost. Stop it with Ctrl+C. Do not expose this development server to your network.

## Workflow

1. Import an MP4, MOV, MKV, WebM, AVI, or M4V video.
2. Choose a speech model (base is the default CPU compromise) and clip length bounds.
3. Find clips, then review the suggested moments in the source player.
4. Adjust start/end seconds and select Original, vertical Fill, Fit with blur, or Gameplay framing.
5. Export an MP4; optionally burn captions on vertical exports. Download links appear when rendering finishes.

FFmpeg comes through imageio-ffmpeg if it is not installed on PATH. Caption rendering requires an FFmpeg build with the libass filter; if your build lacks it, install a full FFmpeg build and put it on PATH. Projects persist across restarts. Jobs run one at a time and are not resumed after stopping the server.

## Current limits and next steps

This is an MVP, not feature parity with OpusClip. Highlight ranking uses explainable transcript heuristics, not semantic video understanding or measured virality. Speech recognition can make mistakes. New transcriptions retain word timestamps. Short phrase and karaoke exports use those timestamps; legacy projects fall back to segment captions until reanalyzed. Framing supports adjustable Fill, Fit with blur, and a manual Gameplay split; speaker tracking is not included. No social publishing, B-roll generation, diarization, is included. Word caption corrections and click-to-seek transcript controls are available. Original video preview depends on the browser's codec support. Exports are limited to ten minutes; review all outputs.

Next priorities: local LLM clip selection (e.g. Ollama), face/speaker-aware crop tracking, and GPU configuration. No paid API is required for the implemented workflow.

## Validation

`python -m unittest discover -s tests` checks ranking, caption timing, and request validation. End-to-end transcription requires downloaded dependencies/model and a sample video.

If a speech model download fails, run `powershell -ExecutionPolicy Bypass -File .\download-model.ps1` in a terminal with internet access. Base is the default; pass `-Model small` to download another size. Cached models load without contacting the model host. PyAV is constrained below v17 for faster-whisper audio decoder compatibility.


## Word caption editing

Open a project and scroll to Word captions. Click a word to seek the preview and select it, edit the selected text, click Apply correction, then Save captions. Restore selected word returns it to the original recognized text. Saved corrections are stored separately from original words and do not change audio or timestamps. Export requires saving any pending corrections first. Reanalysis is blocked for projects with saved corrections to protect those edits.

Choose Karaoke highlight or Short phrases beside Export MP4. Captions split into short groups and break at long pauses. The source-player overlay previews text and highlighting; its screen size and placement are approximate because the source player retains the source aspect ratio. FFmpeg determines final vertical export geometry. Text corrections currently apply throughout a project, rather than separately to each clip.

The bundled model preparation script materializes real files in data/models-local to avoid external cache symlink dependencies on Windows.


## Framing

Choose a Format beside Trim & export. Fill crops to 9:16 and exposes horizontal/vertical focus sliders (a slider only changes framing when that axis has overflow). Fit keeps the whole source centered over a blurred copy. Gameplay fills the top third from the facecam source rectangle and the lower two thirds from the gameplay rectangle. The rectangles use percentages of the source image, from the top-left. Both rectangles must fit within 100%; choose them manually to match your recording.

Seek the source player to a representative frame and click Preview current frame. The PNG uses the exact same framing graph as MP4 export, without captions. Settings apply throughout the clip. Save framing remembers them for the project; export also saves the settings used. Existing exported files remain unchanged. Podcast mode now provides local active-speaker camera estimation and an editable pan timeline. Draggable crop rectangles remain future work.


## Saved clips and headlines

Open a suggestion to edit it, or choose New clip to use your own timestamps. Give it a title, adjust framing/captions, and Save clip. Each clip keeps its settings independently; original suggestion boundaries and text remain available in the project data. Export MP4 saves the clip settings before rendering. Settings persist when the page or server restarts. Unsaved changes trigger a warning when switching clips/projects or leaving the page.

An optional opening headline is burned into the top of the first five seconds (or the whole clip if shorter). It works with all vertical layouts, independently of speech captions. Export history lists title, timestamp, trim, layout, and caption style for new exports. Preview MP4 plays the actual rendered result. Load export settings creates a new draft; it uses current saved project caption corrections for future exports. Each export also records the corrections used at render time. Earlier MP4s remain unchanged. Older exports without recorded settings are labeled accordingly.

Caption corrections remain shared across the project. Saved clip framing, trim, titles, headlines, and caption styles are per clip. Reanalysis is blocked once a project has saved caption or clip edits; import another copy to rerun transcription safely.


## Import from YouTube or Twitch

Paste a link into Video link, choose up to 1080p or 720p, and click Import link. Supported links: YouTube watch videos, Shorts, short youtu.be links, completed YouTube live recordings, Twitch /videos/ VODs, clips.twitch.tv links, and channel /clip/ links. The whole video is imported; timestamps in share links are ignored. Channel pages, playlist-only links, and active/upcoming live broadcasts are rejected.

The app uses yt-dlp to fetch the video, then normalizes it to H.264/AAC MP4 for browser playback. Progress appears in the status area. If only a larger source is available, it is downloaded and reduced to the selected quality. Downloads and conversion can take time for long VODs. When finished, select Find clips to run local transcription. The import preserves the original link and video title. No account login or browser cookies are used; inaccessible, removed, restricted, or expired videos may fail with the service's error. Retry import is available for failed/interrupted imports. Keep yt-dlp current if a site changes: `.venv/Scripts/python.exe -m pip install -U "yt-dlp[default]"`.

Internet access is required for link importing; editing and transcription of cached videos/models remain local. The original source files stay inside each project's data folder.


## Caption design

Caption design adds Arial, Impact, and Georgia, font size and bold, text/highlight colors, outline color/width, shadow, caption position, measured line width, one/two lines, and an optional background box with opacity. Save clip keeps the design independently with that clip; it is also recorded in export settings. Older saved clips load the default design.

Grouping uses local font measurements rather than a fixed word/character count. Lines also break at sentence endings, long pauses, and a four-second phrase boundary. Two-line captions have explicit line breaks in the ASS export. The renderer adds a separate translucent background layer so the text outline remains independent of the box.

Render caption frame uses the actual FFmpeg caption renderer and current clip/framing settings. Seek the source player within the clip range first. Save word corrections before previewing. The source-player overlay is a quick approximation; the rendered frame is authoritative for export geometry. The three fonts are loaded from Windows Fonts on this machine; they are not copied from OpusClip.

FFmpeg defaults to the bundled imageio-ffmpeg binary to avoid inaccessible Windows executable shims. Set LOCAL_CLIP_FFMPEG to an explicit compatible FFmpeg executable to override it.

## Windows desktop app

Open `dist-publishing/Local Clip Studio/Local Clip Studio.exe` to use the app in its own window. Python and a terminal are not required for the packaged version. Run `Install Local Clip Studio.cmd` once to add Desktop and Start menu shortcuts. Keep the whole `dist-publishing/Local Clip Studio` folder together; its `_internal` folder contains the processing dependencies.

This build uses your existing project library and downloaded speech models through `desktop-config.json` beside the executable. Videos, edits, and exports stay in the original `data` folder. If you move that folder, update the configuration's `data_directory` to its full path. A build without a configured library uses `%LOCALAPPDATA%/LocalClipStudio/data`. `LOCAL_CLIP_DATA` overrides either location.

The launcher starts its own local server, waits for it to be ready, and shuts it down when the window closes. It prevents duplicate desktop windows for the same library and blocks closing while a video job is queued or running. Close the browser/server version before editing the same library in the desktop version. Link imports require internet; transcription works offline once the model is downloaded.

Windows uses Microsoft Edge WebView2 for the app window. The executable is a folder-based build, without an automatic updater. To rebuild: install `requirements-desktop.txt` into `.venv`, close the app, and run `build-desktop.ps1`. For source development, `start-desktop.ps1` opens the same native window using the virtual environment. Run the executable with `--self-test` to verify its bundled server, media tools, fonts, downloader, and cached speech model; results go to `desktop-self-test.json` beside the executable and `desktop.log` in the library.


## Clip-first transcription and previews

Find clips now runs a streaming 8 kHz audio activity scan instead of speech recognition. It proposes up to eight time ranges using activity and spacing across the recording. These are rough starting points; they do not understand conversation, detect virality, or automatically track faces. Silent recordings fall back to spaced ranges. All audio is scanned, but it is never transcribed during discovery.

Play clip on a card immediately plays only that source time range, without making a duplicate video. Edit clip opens its trim/framing controls. Transcribe clip (or Transcribe this range in the editor) extracts a bounded 16 kHz WAV and recognizes only that range. Captions retain absolute source timing. Already transcribed intervals are reused, including overlapping clips; trimmed extensions transcribe only missing audio. Existing full transcripts and corrections from older builds remain available. Find clips preserves saved clips and word corrections.

Create styled preview renders a cached 360-pixel, 24 fps preview with that clip's framing and captions. If it needs speech captions, it transcribes only that clip first. When ready, Play styled clip appears on its card. Source previews and styled previews are labeled separately. Styled previews are not final quality exports; Export MP4 produces the full-size video and automatically transcribes only missing audio inside the exported range when captions are enabled. Disable Burn captions to export without speech recognition.

Thumbnails render lazily at 270 pixels and are cached on disk; only two render concurrently. Card videos load on demand and only one card plays at a time. Styled previews render at reduced resolution, rather than rendering a full-size export first. Speech uses one retained int8 CPU model (up to four threads) and greedy decoding. Status polling returns small job responses; library responses omit transcripts. Word editing and caption phrase measurements are scoped to the selected clip and cached between playback updates. Video jobs remain serial to limit CPU and memory use. The first caption request may still need to download the speech model.


## Podcast camera and desktop closing

Choose **9:16 Podcast · follow speaker**, then **Follow speakers in this clip** under Frame your clip. The app saves the clip and analyzes only its selected video/audio range. Local YuNet face detection finds small faces, MediaPipe estimates mouth landmarks on face crops, and mouth-region motion provides a fallback for obscured landmarks. A local speech detector gates switching during pauses. This is an estimate of the visible active speaker, not voice diarization or identity recognition. Camera cuts, laughter, crosstalk, microphones, and profile views can cause incorrect choices. All detection runs locally; the packaged app includes both face models.

Minimum speaker hold prevents rapid switching. Pan duration controls the transition between horizontal camera centers; zero makes a hard cut. Review Create styled preview before exporting. Camera points use absolute source seconds and horizontal center percentages, one `seconds, percent` pair per line. You can seek the wide source player, choose a center percentage, and Add point at playhead to correct the timeline manually. Keep points in increasing time order, then Save clip. Manual points also work without running detection. Trimming a clip preserves source-time alignment. The wide source player remains unchanged; rendered frames, styled previews, and exports apply the camera movement.

The Windows close handler now returns immediately and checks unsaved edits on a worker thread. It never waits for WebView JavaScript on the native window thread. If the editor does not answer within three seconds, it offers a close confirmation; unsaved changes also require confirmation. Active processing still needs to finish before closing, with a responsive notice instead of a frozen window. Saved projects and exports are unchanged.


### Automatic Podcast rendering

Selecting Podcast mode is now sufficient for styled previews and exports: an empty camera timeline automatically triggers speaker detection before rendering. Failed tracking stops the render with an error instead of silently creating a centered video. The separate Follow speakers button reruns detection when desired; manual nonempty timelines are preserved. Fixed-center Podcast previews produced by earlier builds are hidden and are never reused as valid cached previews. Completed previews open in a separate Rendered clip preview player; the wide source player remains the editing view.


## TikTok and Instagram publishing

Publishing & setup opens the connection guide and upload panel. A finished Export MP4 can be sent to one or both connected accounts, with a caption and explicit upload approval. Upload / publish in Export history selects that file for review. Upload the next export automatically is an optional, one-export setting; it clears when the export request is accepted. Automatic TikTok uploads use inbox drafts. Direct Post requires reviewing a finished MP4 and explicitly choosing a visibility option returned by TikTok.

Your current Instagram Personal account cannot publish through the professional API. To use this integration, switch to Creator or Business yourself, link it to a Facebook Page, and configure a Meta developer app with Facebook Login for Business and Instagram publishing permissions. Use an authorized user/Page token with instagram_basic, instagram_content_publish and pages_read_engagement, plus the linked Instagram professional account ID. The app uses Meta's resumable upload flow: local file bytes go directly to rupload.facebook.com, followed by container processing and media_publish. No public video server is required. App roles, advanced access, business verification and app review may be required by Meta.

TikTok needs a registered developer app with Login Kit and Content Posting API. Authorize your own account through that app's registered OAuth flow and obtain a user token with user.info.basic plus video.upload (inbox drafts) and/or video.publish (Direct Post). Direct Post queries current creator options and checks the account duration limit. Unaudited clients are restricted to private viewing, and public posting requires a successful TikTok audit. Personal-use upload tools are not guaranteed audit approval. Inbox uploads still require the creator to open TikTok's inbox notification and finish posting. The inbox upload API does not transfer the caption entered here; copy it into TikTok yourself.

This first integration accepts authorized developer access tokens; it does not host a public OAuth callback or refresh expired tokens. Replace expired tokens in Connections. Do not paste passwords or tokens into chat. Tokens are stored only in data/publishing/accounts.dpapi using Windows DPAPI for the current Windows user. The API returns account labels and IDs, never tokens. The app requires a same-origin publishing nonce for connection changes and publication requests. Signed upload URLs are restricted to platform hosts, redirects are disabled, and binary uploads are bounded in memory.

Upload history distinguishes queued, uploading, processing, draft_ready, published and check_required. A platform acknowledgement is not treated as publication. The app never retries an uncertain submission automatically, and repeat requests for the same export/platform/account return the existing job to avoid duplicate posts. An interrupted upload is marked check_required after restart; inspect the platform before attempting another post. Live publication has not been tested without connected accounts. Unit tests use simulated platform responses and do not upload videos. Keep the app open until pending uploads finish.

Official references:
- https://developers.tiktok.com/docs/en/content-posting-api-get-started
- https://developers.tiktok.com/docs/en/content-posting-api-reference-upload-video
- https://developers.tiktok.com/docs/en/content-posting-api-media-transfer-guide
- https://github.com/fbsamples/reels_publishing_apis/tree/main/insta_reels_publishing_api_sample
- https://www.postman.com/meta/instagram/documentation/6yqw8pt/instagram-api

The current desktop update is installed in `dist-virality/Local Clip Studio`; Desktop and Start menu shortcuts target this build. Earlier build folders use the same library, so do not run multiple builds against the library at once.

## Delete and restore projects

Each project in the library has a Delete button. Confirm to move its source video, saved clips, captions, previews, and exports into Recently deleted. Unsaved edits are discarded only after confirmation. Projects with queued processing or active uploads cannot be deleted until that work finishes.

Open Recently deleted in the sidebar and select Restore to return a project to the library. Deleted files are kept locally in data/.trash, including across app restarts, and still occupy disk space. To free space, choose Delete permanently next to a project in Recently deleted and confirm the dialog. This erases that project's source video, clips, captions, previews, and exports and cannot be undone. Restore remains available until permanent deletion is confirmed. Shared speech models, publishing connections, and other projects are preserved. A partial file error keeps the deleted project visible so you can retry.

The refreshed interface uses neutral light or charcoal surfaces, lime actions, compact task cards, and responsive spacing. Existing clip processing, editing, captions, previews, import, and publishing behavior is retained.

The final layout polish adds consistent control spacing, stacked phone layouts, readable 16px mobile inputs, and touch targets of at least 44px on phones. Import, clip editing, captions, framing, exports, publishing, and project deletion remain available at narrow widths. The desktop window can now shrink to 360px wide. Layout checks cover browser widths from 320px through 1440px.

## Light and dark appearance

Use Appearance in the header to choose Light or Dark. The preference is saved in data/ui-settings.json and applied before the page renders, including after the desktop app restarts on a new local port. This changes app surfaces and controls only; caption designs, rendered previews, and exported videos retain their saved colors. Light is the initial default.

The creator workspace finishing pass adds a selected-project indicator, project and export counts, duration and preview-state badges, a compact import area, and section navigation for clips, editing, framing, captions, and exports. Preview badges disappear during playback so they do not cover video controls. The visual direction references the public OpusClip clip-results demo; processing, ranking, and export behavior are unchanged. No OpusClip assets or code are bundled.

## Everyday workflow upgrade

- Search the project library and sort it by recent edits or name. Rename the open project without resetting clip edits.
- Search clips by title, saved transcript text, or saved word corrections. Filter saved edits or ready previews and sort by source time, length, or title. The gallery initially renders 12 cards; Show 12 more keeps large projects responsive.
- Ctrl+S saves caption corrections and clip settings. Save captions also applies text typed into the selected-word field. New edits made while an earlier save is in flight remain marked unsaved. Captions and preview badges refresh after saving corrections.
- Download SRT, VTT, or plain text for the selected range from Word captions. Save edits first. Subtitle times are relative to the clip; only saved corrections and in-range captions are included.
- New file uploads are queued for local playback preparation. Compatible H.264/AAC tracks are remuxed rather than re-encoded; other codecs are converted to H.264/AAC MP4. The file you selected on your computer is never modified. A failed preparation keeps the uploaded staging copy for Retry import; successful preparation removes only that staging copy after saving the playable MP4.
- If an existing source cannot play, Prepare playback can make it compatible. The original app copy is retained as source-before-playback-repair.mp4 in the project. This requires additional disk space. Clip edits, words, corrections, and exports are preserved.
- Upload progress and processing progress are shown when available. Polling reconnects after temporary connection failures without automatically resubmitting exports or uploads.
- An unreadable project manifest is listed as needing recovery instead of blocking the library. Its files are preserved, and Recently deleted can still retain and restore the folder. A failed project open leaves the previous editor selected.
- Atomic project saves retry briefly when Windows indexing or antivirus temporarily locks the manifest. If all attempts fail, the previous manifest remains intact and project.tmp contains the attempted save. The app does not automatically overwrite a saved project from that temporary file.
- Opening a second desktop instance now reports that the library is already open instead of a misleading permission error.

Regression checks include real remux/conversion fixtures, playback-repair rollback, project metadata preservation, caption timing and escaping, and the Windows process lock. UI checks use an isolated library, including deliberately delayed saves and an actual caption download. Live social-platform publishing still requires the previously documented account setup and has not been exercised by these tests.


### Local AI conversation and gameplay review

Choose **Local AI · conversation + gameplay** in Discovery, choose the content type, and click **Check local AI**, then **Find clips**. Install Ollama from https://ollama.com/download/windows and download `gemma3:4b` with `ollama pull gemma3:4b`. The app connects only to `127.0.0.1:11434`, ignores HTTP proxy environment variables, refuses redirects and rejects cloud-backed/text-only models. No hosted AI API key or paid inference tokens are used. Model downloads require internet; inference uses local CPU/GPU and memory.

The quick audio scan selects up to eight candidate ranges. Only those ranges are transcribed (cached captions and corrections are reused), and three 640px chronological frames per range are sent to the local vision model. This is candidate review, not exhaustive understanding of the whole video or reliable detection of every gameplay event. Silent footage can still be reviewed visually. Existing saved clips and word corrections are kept. On AI failure the previous gallery is preserved, although completed candidate transcriptions remain cached.

Candidates are ranked by an editorial score from 0–100: hook 30%, payoff 25%, clarity 20%, novelty 15%, emotion 10%. **Why this score?** shows model evidence, component scores and an editing suggestion. These subjective scores have not been calibrated against audience performance and are not probabilities of virality. A three-frame sample may miss fast action or misunderstand gameplay. Review the source preview before publishing. The original Quick activity scan remains the default and does not use an LLM.


### Repository virality benchmark

The Discovery selector now offers **Repository virality benchmark** (no Ollama required) and **Repository + local AI review**. Both rank new candidates with the published linear coefficients from https://github.com/123angmish/ai-virality-predictor, pinned at commit `89a56f10895fddce7cb2d4da8159e28ec300d6ad`. The combined mode retains the local model's separate conversation/gameplay assessment. Existing saved clips, scores and corrections are not silently rewritten; run Find clips in a new mode for new suggestions.

The repository's actual `train_model.py` and `model_metadata.json` describe LinearRegression on a synthetic benchmark, despite older README claims about real engagement data and gradient boosting. Our implementation uses its published rounded coefficients and original 10–98 clamp, without loading the upstream pickle or running the upstream server. Model metadata, provenance and the MIT license are included in `assets/virality_predictor` and the desktop bundle.

The upstream extractor contains constant default audio, speech, color and text values plus canned summaries. We replace available features with real, bounded measurements from each selected candidate: grayscale frame differences (opening motion and approximate cuts), normalized audio RMS, caption/correction word count per minute, HSV saturation and source aspect. Video is sampled at 8 fps with the longest edge at 160px, across the entire candidate; this is an adaptation of the upstream feature conventions, not an identical extractor. No source video or captions leave the computer. Only candidate clips are transcribed.

Text-overlay coverage is **not measured**. The displayed score uses the synthetic training range midpoint (0.4), and an accompanying range varies coverage from 0 to 0.8. This is an input-assumption range, not a confidence interval. The breakdown lists actual signals, source framing, assumptions and inputs outside training ranges. Silence, no speech or monochrome visuals remain zero rather than receiving optimistic defaults. Failed extraction keeps the previous gallery. Gameplay motion can resemble cuts, and source scores do not evaluate the final cropped/captioned export.

This model has no demonstrated predictive calibration on real audience outcomes. A good synthetic benchmark score cannot establish that a clip will go viral, and its weights can reward properties (including landscape aspect and faster speech) that may not suit a particular platform. Use the score to compare candidates alongside content review and your own performance data.
