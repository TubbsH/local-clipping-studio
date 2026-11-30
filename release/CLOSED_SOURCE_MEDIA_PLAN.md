# Closed-source media migration

User decision: prepare a closed-source application sold by public developer **Tubl**. This document does not grant a license to third-party code or certify legal compliance.

## Evidence from the current development build

- `imageio-ffmpeg` carries FFmpeg 7.1, explicitly built with `--enable-gpl --enable-version3`, libx264 and libx265.
- The PyAV 16.1.0 wheel also carries libx264/libx265 DLLs. Its FFmpeg runtime reports LGPLv3, while its configuration lists those encoders. That inconsistency is not a sufficient basis to clear the binary for a proprietary product. Record both pieces of evidence; replace/rebuild rather than relying on a package's top-level BSD license.
- `faster-whisper` imports PyAV for decoding, so simply removing PyAV from the app's own imports does not remove it from the distributed process.

## Technical approach

1. Build in a new official PSF-signed CPython environment, leaving the working preview environment intact.
2. Obtain checksum-verified LGPL shared FFmpeg binaries plus headers/import libraries and pinned source/build provenance.
3. Rebuild PyAV against those libraries. Inspect the resulting runtime configuration, shared-library license strings and DLL inventory. Do not include stock GPL encoder DLLs from the old wheel.
4. Use an encoding backend available in the LGPL build. Probe software H.264 capabilities and verify audio, caption rendering, all framing layouts, thumbnails, previews, imports and exports. Do not silently substitute an unavailable encoder or silently ship libx264 in the supposedly closed-source candidate.
5. Ensure the standalone FFmpeg, PyAV FFmpeg DLLs, OpenCV codec plugin and other native libraries are all included in the final binary/license inventory. LGPL still has redistribution/source/relinking requirements to review.
6. Provide the applicable licenses, exact source/build correspondence and replacement/relinking information appropriate to the selected components. Final legal review and codec/patent considerations remain separate from the automated technical screen.

No source license for Tubl's application is changed by this migration. No Steamworks SDK/DRM is linked yet. Valve warns that combining copyleft code with Steamworks SDK can be problematic; do not add it until the final dependency/licensing approach is reviewed.
