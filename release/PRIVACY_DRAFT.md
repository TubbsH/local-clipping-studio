# Operational privacy draft

Public developer label: **Tubl**. Legal publisher identity and public support contact remain unset.

This describes the current application architecture. It is not a finalized jurisdiction-specific legal policy; the publisher must add its identity, contact and applicable legal terms before public sale.

Video editing, speech recognition, face/mouth analysis, previews and exports execute on the user's machine. Face processing estimates framing and visible mouth activity; it does not identify people. The app itself has no built-in analytics, automatic telemetry or automatic support uploads.

The application uses the network when users download speech models, import supported links, open external documentation or explicitly connect/publish to social platforms. Optional vision inference is sent to a loopback Ollama service, with cloud-backed models rejected by the app. Steam, Ollama and other separately installed tools have their own services, update behavior and policies.

Local data includes recordings, thumbnails, previews, transcriptions, word corrections, framing, export history and optional publishing records. Customer builds store data outside the application/Steam install under the legacy-compatible `%LOCALAPPDATA%/LocalClipStudio/data` location unless the user/developer explicitly configures an override. Recently deleted projects remain locally until restored or permanently deleted. Uninstalling the application does not automatically erase the user's library. Backups are the user's responsibility until a managed backup feature is introduced.

On Windows, connected publishing tokens are protected with DPAPI for the current Windows user. Never bundle a developer credential store or enable Steam Cloud on the data directory. Local logs can contain error details and paths. The in-app diagnostic export deliberately omits raw logs, file paths, project names, media, transcripts, URLs and tokens. Users decide whether to share that diagnostic file; the app does not send it automatically.
