# Local Clipping Studio: public release gates

Status: **0.4.0-preview.1 — commercial preview; not ready for public sale.**

## Release direction

Public developer label: **Tubl**. Source distribution preference: **closed source**. Steamworks has not yet been registered; support email, website, legal publisher identity and App/Depot IDs are unset. See `YOUR_STEAMWORKS_STEPS.md` for the steps you must complete yourself.

The new release environment uses verified official CPython 3.13.17. Its base packages are installed, while the LGPL-linked PyAV decoder rebuild is pending Microsoft compiler installation. A checksum-verified LGPL FFmpeg CLI has passed technical screening and real renders for five framing layouts plus captioned H.264/AAC export. This does not yet clear the entire candidate: the current installed preview and stock decoder remain development-only. See `runtime-provenance.json` and `CLOSED_SOURCE_MEDIA_PLAN.md`.

## Implemented preparation

- Customer-facing name, version resource, first-run setup and F1 help.
- In-app speech model preparation, readiness feedback and private diagnostic download.
- Localhost Host/Origin checks for browser requests.
- Reproducible customer staging with no developer library pointers, tokens, project state or model caches; SHA-256 file manifest.
- Collected installed dependency notices and pinned repository model attribution. This inventory is not a complete native-binary SBOM.
- Store description draft, operational privacy draft and acceptance checklist.

## Distribution and license review before taking money

1. The actual bundled FFmpeg identifies itself as `7.1-essentials_build-www.gyan.dev`, enables `--enable-gpl --enable-version3`, and includes libx264/libx265 and other components. Selling open-source software can be permitted, but redistribution obligations still apply. Obtain a review of the intended packaging/linking and supply the required corresponding source/notices, or replace it with a reviewed distribution/encoding strategy. Do not assume subprocess use automatically answers every licensing question. Audit PyAV's bundled FFmpeg DLLs too. Official guidance: https://www.ffmpeg.org/legal.html
2. Confirm model asset terms for MediaPipe FaceLandmarker and YuNet. Preserve applicable notices. Optional Gemma is downloaded separately; accurately document terms and required notices if redistribution is added later: https://ai.google.dev/gemma/terms
3. Use a standard, reviewed CPython build for public shipping. The current developer Python modifies SSL initialization and requires `codex-rejected-cas.pem`; do not remove it from this preview (that breaks SSL), but do not mistake this environment-specific build for the final redistributable runtime.
4. Review Python, .NET/pythonnet, WebView2, Node, downloader and native libraries, not just top-level Python package license labels. Re-run `tools/collect_notices.py` from the final build environment and complete the binary/license inventory.
5. Choose publisher/business identity and support contact, finalize a reviewed commercial license/EULA and privacy/support policy, and verify product name availability. Sign the executable/installer with your publisher certificate. No legal clearance or trademark search has been completed by this engineering pass.

## Steamworks work requiring your account

Steam lists Audio/Video Production among potentially accepted non-game software categories: https://partner.steamgames.com/steamdirect/

- Register the publisher, complete identity/bank/tax onboarding and pay the Steam Direct product fee yourself. Verify current fee/timing requirements in Steamworks before setting a date: https://partner.steamgames.com/doc/gettingstarted/onboarding
- Create the actual App ID and Windows depot, choose price/territories and set launch to `Local Clipping Studio.exe`, working directory the application folder. Do not invent an App ID or publish the supplied templates unchanged.
- Configure prerequisites: supported Windows x64, WebView2 and reviewed native runtime dependencies. Test under a non-admin Windows account with a genuinely fresh install. No Steam Deck, Linux, macOS or minimum-hardware certification has been done.
- Complete the Content Survey accurately for the final build. Describe local transcription and optional live-generated titles/review text; verify Valve's current disclosure requirements for this software category: https://partner.steamgames.com/doc/gettingstarted/contentsurvey
- Finalize actual screenshots, trailer, capsule/library artwork and store claims. Use recordings you have redistribution rights to. Do not market the synthetic benchmark as validated viral prediction.
- Submit store page and build for review; meet current waiting/Coming Soon requirements. Release only after Valve approval and all gates here pass. https://partner.steamgames.com/doc/store/review_process
- Steamworks SDK ownership checks/DRM are not integrated. The program currently runs without a Steam login. Decide on an ownership model deliberately; no activation server or paid credits are needed for local processing.
- Keep large project media, model caches, credential stores and desktop browser profiles out of Steam Cloud. Do not enable automatic sync for the data folder.

## Build and stage

Run from a reviewed Windows build environment:

```powershell
.venv/Scripts/python.exe tools/collect_notices.py
powershell -ExecutionPolicy Bypass -File build-desktop.ps1 -OutputDirectory dist-commercial-preview
.venv/Scripts/python.exe tools/stage_customer_build.py "dist-commercial-preview/Local Clipping Studio" "dist-customer-preview/Local Clipping Studio"
```

The personal preview keeps this user's existing configured library. The staged customer preview omits that configuration and defaults to LocalAppData. Staging refuses to overwrite an earlier candidate. Preserve a versioned candidate elsewhere before preparing another. `build-desktop.ps1 -CustomerBuild` can also omit the developer configuration directly.

The automated `PREVIEW_RELEASE_AUDIT.json` intentionally retains unresolved release blockers. A clean private-state scan is not permission to publish or a guarantee of license/security compliance. Review `QA_CHECKLIST.md`, complete fixes and re-audit the final signed build.
