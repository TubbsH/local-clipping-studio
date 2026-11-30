# Retail acceptance checklist

Automated tests and a successful development-machine launch do not replace these checks.

- [ ] Fresh non-admin Windows account: launch from a path with spaces/non-ASCII characters, standard Steam library and a read-only install folder.
- [ ] WebView2 absent/present; prerequisite installation uses the official redistributable and produces actionable failures.
- [ ] Customer build has no `desktop-config.json`, project files, credentials, model caches, logs or developer paths in configuration/docs. User data goes to LocalAppData and survives an application update.
- [ ] Test first-run speech download, interrupted download/retry, offline cached model, low disk and a temporarily unavailable model host.
- [ ] Small and long local recordings; all advertised input containers/codecs; muted/no-audio media; preparation failure/retry; 4K and variable-frame-rate samples.
- [ ] Clip-only transcription, corrected-word save/download, trim boundaries, styled previews, full exports and all framing layouts.
- [ ] Speaker following with real podcast fixtures: no-face, occlusion, crosstalk and manual correction. Keep accuracy claims limited.
- [ ] Repository and optional vision scoring work independently; unavailable Ollama and invalid output preserve the gallery. Synthetic-data limitations and assumptions remain visible.
- [ ] App stays responsive, limits resource use, shuts down normally and handles power loss/restart. No duplicate instance/library corruption.
- [ ] Project rename/search, soft delete/restore/permanent-delete confirmations, multiple project switches and unsaved edits.
- [ ] Localhost Host/Origin isolation, malformed input, inaccessible files and empty/corrupt metadata. Complete a dedicated security review before sale.
- [ ] Light/dark, keyboard-only navigation, F1/Escape, 100–200% DPI, small displays and screen-reader labels; no overflow.
- [ ] Optional social publishing: platform app approval/account restrictions, expired tokens, error recovery and uncertainty/duplicate prevention. Tests must use controlled accounts; no unrequested live posts.
- [ ] License/source archive complete; standard runtime rebuild; digital signatures; antivirus false positives reviewed; no misleading marketing or third-party media in store assets.
- [ ] Private Steam beta test on machines without Python/FFmpeg/Ollama installed, update/rollback and uninstall/reinstall with library retention.
- [ ] Final store/build review, pricing, supported territories and support workflow verified by publisher in Steamworks.
