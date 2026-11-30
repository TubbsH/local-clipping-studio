# Local Clipping Studio

Free, open-source desktop app for turning long recordings into short vertical clips. Everything runs on your own PC.

Source code and updates: https://github.com/TubbsH/local-clipping-studio

## Getting started

1. Start `Local Clipping Studio.exe`. Keep this whole folder together, including the `_internal` folder.
2. If Windows SmartScreen says it "protected your PC", click **More info → Run anyway**. The app isn't code-signed yet.
3. Press **F1** (or open **Help & setup**) and prepare a speech model once. That first download needs internet; after that captions work offline.
4. Create a project from a video file or a YouTube/Twitch link, click **Find clips**, open a clip, trim/frame/caption it, then **Export MP4** and **Download MP4**.

Requires Windows 10/11 (64-bit) with Microsoft Edge WebView2, which is already installed on most PCs. Python and FFmpeg are bundled.

## Where your files live

Projects are saved in `%LOCALAPPDATA%\LocalClipStudio\data`, outside this folder, so updating the app keeps your library. Back it up while the app is closed. Deleting this folder does not delete your projects.

## Optional extras

- **Smart AI clip finding** (the default in Find clips) needs [Ollama](https://ollama.com) installed separately, plus `ollama pull gemma3:12b` (about 8 GB; a GPU with 10 GB+ memory is recommended, smaller models like `gemma3:4b` also work). Without Ollama, choose **Quick activity scan**.
- **Auto-publishing** to TikTok/Instagram needs your own platform developer access; see **Publishing & setup** in the app.

AI scores and suggestions are rough estimates and can be wrong. They don't predict how a clip will perform.

## Privacy

Video editing, transcription, face framing, previews and exports all run locally. The app has no analytics and no automatic uploads. The internet is used only for model downloads, link imports and publishing you start yourself.

## License

MIT License. See `LICENSE`. Bundled third-party components keep their own licenses: see **Help & setup** or `_internal/static/third-party-notices.txt`.
