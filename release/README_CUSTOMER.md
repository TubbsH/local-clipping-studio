# Local Clipping Studio — Commercial preview

This preview is for evaluation. It has not completed the public release checklist or Steam review.

Start `Local Clipping Studio.exe`. Keep the complete app folder and `_internal` folder together. Python is bundled. Windows WebView2 must be installed; include its official installer/prerequisite in the final Steam deployment.

Open **Help & setup** (or press F1). Prepare a speech model once to use offline captions. Model download requires internet. Upload a short recording, find moments, trim/frame a clip, correct its captions, create a styled preview and export MP4.

Quick activity scanning and repository benchmark scoring do not need Ollama. Optional conversation/gameplay review requires a separately installed Ollama and a downloaded local vision model. Processing is local; no paid cloud AI credits are required. AI feedback and synthetic benchmark scores can be wrong and do not guarantee audience performance.

Customer projects are saved in `%LOCALAPPDATA%\LocalClipStudio\data`, outside the app install directory. The legacy folder name is intentional for upgrade compatibility. Back it up while the app is closed. A developer `LOCAL_CLIP_DATA` override, if explicitly set, takes precedence. No developer library, account tokens, project files or speech/vision model caches are included in this customer preview.

Internet is needed for supported video-link imports, model downloads and optional social publishing. Upload only media you have permission to use. Social publishing requires your own platform account/access and is not guaranteed to be available for every account. Downloaded model and third-party licenses apply.

For problems, open Help & setup and download private diagnostics. Inspect it before sharing it yourself. This preview has no automatic support upload, analytics or automatic updater. Close after video, model and social-upload jobs finish. Steam would provide application updates after an eventual approved release.

Third-party notices are available from Help & setup and `_internal/static/third-party-notices.txt`. This preview's commercial licensing/support terms are not finalized. Do not redistribute as a final retail product until the accompanying release audit has been resolved.
