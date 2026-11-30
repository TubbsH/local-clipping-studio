"""Bounded-memory highlight discovery without running speech recognition."""
import math
import re
import subprocess
import time

import numpy as np

HIDDEN = getattr(subprocess, 'CREATE_NO_WINDOW', 0)


def duration_of(source, ffmpeg):
    result = subprocess.run([ffmpeg, '-hide_banner', '-i', str(source)],
                            capture_output=True, text=True, creationflags=HIDDEN, timeout=30)
    match = re.search(r'Duration: (\d+):(\d+):(\d+(?:\.\d+)?)', result.stderr)
    if not match:
        raise ValueError('Could not read the video duration')
    h, m, s = map(float, match.groups())
    return h * 3600 + m * 60 + s


def pick_windows(energy, duration, minimum, maximum):
    length = min(duration, max(minimum, min(maximum, 45)))
    if duration <= 0:
        return []
    # Compare activity within this recording, rather than assuming a microphone volume.
    values = np.asarray(energy or [0], dtype=float)
    level = float(np.percentile(values, 80)) or 1
    activity = np.clip(values / level, 0, 2)
    prefix = np.concatenate(([0.0], np.cumsum(activity)))
    candidates = []
    for start in range(0, max(1, int(duration - length) + 1), max(1, int(length / 3))):
        end = min(duration, start + length)
        a, b = min(start, len(values) - 1), min(math.ceil(end), len(values))
        score = float((prefix[b] - prefix[a]) / max(1, b - a))
        candidates.append(dict(start=float(start), end=round(end, 3), activity=score))
    chosen = []
    while candidates and len(chosen) < 8:
        # A small spread bonus keeps a long recording's suggestions from clustering.
        def rank(c):
            distance = min((abs(c['start'] - p['start']) / duration for p in chosen), default=1)
            return c['activity'] + min(.4, distance)
        best = max(candidates, key=rank)
        chosen.append(best)
        candidates = [c for c in candidates if all(
            max(0, min(c['end'], p['end']) - max(c['start'], p['start'])) <
            .2 * min(c['end'] - c['start'], p['end'] - p['start']) for p in chosen)]
    for i, c in enumerate(chosen):
        c.update(title=f'Moment {i + 1}', text='', score=None,
                 discovery='audio_activity', activity=round(c['activity'], 3))
    return chosen


def scan_video(source, ffmpeg, minimum, maximum, progress):
    duration = duration_of(source, ffmpeg)
    command = [ffmpeg, '-v', 'error', '-threads', '2', '-i', str(source),
               '-vn', '-ac', '1', '-ar', '8000', '-f', 's16le', 'pipe:1']
    energy = []
    last_report = 0
    last_percent = -1
    with subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          creationflags=HIDDEN) as process:
        try:
            while block := process.stdout.read(16000):
                samples = np.frombuffer(block[:len(block)//2*2], dtype='<i2').astype(np.float32)
                energy.append(float(np.sqrt(np.mean(samples * samples))) if samples.size else 0)
                percent = min(100, int(len(energy)/duration*100))
                now = time.monotonic()
                if percent != last_percent and (now - last_report >= .25 or percent == 100):
                    progress(f'Scanning audio activity: {percent}% · no transcription')
                    last_report, last_percent = now, percent
            error = process.stderr.read().decode(errors='replace')
            process.wait()
            if process.returncode and 'does not contain any stream' not in error:
                raise RuntimeError(error[-800:])
        finally:
            if process.poll() is None:
                process.kill(); process.wait()
    return pick_windows(energy, duration, minimum, maximum), duration


def missing_ranges(start, end, covered):
    cursor = start
    gaps = []
    for a, b in sorted(covered):
        if b <= cursor or a >= end:
            continue
        if a > cursor + .02:
            gaps.append((cursor, min(a, end)))
        cursor = max(cursor, b)
    if cursor < end - .02:
        gaps.append((cursor, end))
    return gaps
