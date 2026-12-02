#!/usr/bin/env python3
"""Prepare locally supplied audio for the Pulsefield Android ZIP importer.

This intentionally never downloads or streams audio. Supply recordings you may
use locally; the analysis is a starting point for human review, not transcription.
"""
from __future__ import annotations
import argparse
import csv
import difflib
import hashlib
import json
import math
import re
import shutil
import subprocess
import tempfile
import unicodedata
import zipfile
from pathlib import Path

import numpy as np

SAMPLE_RATE = 16000
HOP = 160  # 10 ms
FRAME = 512
AUDIO_EXTS = {'.mp3', '.m4a', '.mp4', '.aac', '.ogg', '.opus', '.flac', '.wav'}


def decode(path: Path) -> np.ndarray:
    """Decode the complete file, rejecting decoder errors and empty streams."""
    cmd = ['ffmpeg', '-v', 'error', '-xerror', '-i', str(path), '-map', '0:a:0',
           '-vn', '-ac', '1', '-ar', str(SAMPLE_RATE), '-f', 's16le', '-']
    result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if result.returncode:
        raise ValueError('audio decode failed: ' + result.stderr.decode('utf-8', 'replace')[-500:])
    if len(result.stdout) < SAMPLE_RATE * 2 or len(result.stdout) % 2:
        raise ValueError('audio is empty, under one second, or incomplete')
    return np.frombuffer(result.stdout, dtype='<i2').astype(np.float32) / 32768.0


def metadata(path: Path) -> dict:
    cmd = ['ffprobe', '-v', 'error', '-show_entries', 'format_tags=title,artist:stream_tags=title,artist',
           '-of', 'json', str(path)]
    r = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    data = json.loads(r.stdout or b'{}') if r.returncode == 0 else {}
    tags = {}
    for stream in data.get('streams', []):
        tags.update(stream.get('tags', {}))
    tags.update(data.get('format', {}).get('tags', {}))
    tags = {k.lower(): v for k, v in tags.items()}
    # A common local filename convention is Artist - Title; metadata wins.
    parts = path.stem.split(' - ', 1)
    return {'artist': tags.get('artist') or (parts[0] if len(parts) == 2 else 'Unknown artist'),
            'title': tags.get('title') or (parts[1] if len(parts) == 2 else path.stem)}


def norm(s: str) -> str:
    s = unicodedata.normalize('NFKD', s).encode('ascii', 'ignore').decode().lower()
    return ' '.join(re.findall(r'[a-z0-9]+', s))


def match_catalog(meta: dict, rows: list[dict]) -> dict | None:
    """Require both title and artist matches. Ambiguous/near matches stay unmatched."""
    title, artist = norm(meta['title']), norm(meta['artist'])
    if not title or not artist or artist == 'unknown artist':
        return None
    scored = []
    for row in rows:
        rt, ra = norm(row.get('title', '')), norm(row.get('artist', ''))
        ts = difflib.SequenceMatcher(None, title, rt).ratio()
        ars = difflib.SequenceMatcher(None, artist, ra).ratio()
        # A featured artist can make the display strings different; primary artist
        # must still be present rather than matching solely on a common title.
        if artist and ra and (artist in ra or ra in artist):
            ars = max(ars, .9)
        if ts >= .9 and ars >= .85:
            scored.append(((ts + ars) / 2, row))
    scored.sort(key=lambda x: x[0], reverse=True)
    if not scored or (len(scored) > 1 and scored[0][0] - scored[1][0] < .04):
        return None
    return scored[0][1]


def features(samples: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Spectral-flux onset envelope and RMS in 10ms steps, including silence."""
    if len(samples) < FRAME:
        return np.array([]), np.array([])
    windows = np.lib.stride_tricks.sliding_window_view(samples, FRAME)[::HOP]
    window = np.hanning(FRAME).astype(np.float32)
    flux = np.zeros(len(windows), dtype=np.float32)
    rms = np.zeros(len(windows), dtype=np.float32)
    previous = np.zeros(FRAME // 2 + 1, dtype=np.float32)
    for start in range(0, len(windows), 512):
        frames = windows[start:start + 512]
        rms[start:start + len(frames)] = np.sqrt(np.mean(frames * frames, axis=1))
        spectrum = np.log1p(np.abs(np.fft.rfft(frames * window, axis=1))).astype(np.float32)
        prior = np.concatenate([previous[None, :], spectrum[:-1]], axis=0)
        flux[start:start + len(frames)] = np.maximum(spectrum - prior, 0).mean(axis=1)
        previous = spectrum[-1]
    return flux, rms


def detect(samples: np.ndarray) -> tuple[list[tuple[int, float]], dict]:
    flux, rms = features(samples)
    if len(flux) < 10 or np.max(rms, initial=0) < 1e-4:
        return [], {'beatConfidence': 0.0, 'warning': 'silence or no usable onsets'}
    # Adaptive local threshold rejects low-level noise while retaining quiet intros.
    padded = np.pad(flux, 25, mode='edge')
    local = np.mean(np.lib.stride_tricks.sliding_window_view(padded, 51), axis=1)
    threshold = np.maximum(local * 1.45, np.quantile(flux, .45))
    peaks = np.where((flux[1:-1] > flux[:-2]) & (flux[1:-1] >= flux[2:]) &
                     (flux[1:-1] > threshold[1:-1]) & (rms[1:-1] > .002))[0] + 1
    # Peak time is referenced to the start of the analysis frame, not its center;
    # attacks may precede the first positive spectral flux by one hop.
    onsets = []
    for i in peaks:
        t = int(round(i * HOP * 1000 / SAMPLE_RATE))
        value = float(flux[i] / max(local[i], 1e-8))
        if onsets and t - onsets[-1][0] < 90:
            if value > onsets[-1][1]:
                onsets[-1] = (t, value)
        else:
            onsets.append((t, value))
    # Flux autocorrelation is a tempo estimate only; no assumption of constant
    # tempo is made when placing notes. Weak confidence is surfaced for review.
    env = np.maximum(flux - local, 0)
    env = env - env.mean()
    denom = float(np.dot(env, env))
    correlations = []
    for lag in range(30, 93):  # 65-200 BPM
        correlations.append(float(np.dot(env[:-lag], env[lag:]) / denom) if denom else 0)
    best = int(np.argmax(correlations)) + 30
    confidence = max(0.0, correlations[best - 30])
    info = {'estimatedBpm': round(6000 / best, 1), 'beatConfidence': round(confidence, 4),
            'onsetCount': len(onsets), 'warning': 'weak beat detection; review manually' if confidence < .08 else 'automatic chart requires listening review'}
    return onsets, info


def make_notes(onsets: list[tuple[int, float]], duration_ms: int, difficulty: str) -> list[dict]:
    if not onsets:
        return []
    gap = {'Easy': 450, 'Normal': 245, 'Hard': 145}[difficulty]
    # Stronger events win in each conflict window; do not alter timestamps.
    notes = []
    for t, strength in onsets:
        if t < 250 or t >= duration_ms - 100:
            continue
        if notes and t - notes[-1]['timeMs'] < gap:
            if strength > notes[-1]['_strength'] * 1.25:
                notes[-1]['timeMs'], notes[-1]['_strength'] = t, strength
            continue
        # A repeating four-lane motif gives phrases a consistent spatial shape.
        # No algorithmic claim is made that this is vocal or melodic transcription.
        lane = (0, 2, 1, 3, 1, 2, 0, 3)[len(notes) % 8]
        notes.append({'timeMs': t, 'lane': lane, 'durationMs': 0, '_strength': strength})
    for n in notes:
        del n['_strength']
    return notes


def validate_chart(chart: dict) -> list[str]:
    errors = []
    duration = chart.get('durationMs', 0)
    for difficulty in ('Easy', 'Normal', 'Hard'):
        notes = chart.get('difficulties', {}).get(difficulty, {}).get('notes', [])
        if not notes:
            errors.append(f'{difficulty}: no notes')
            continue
        lane_end = [-1] * 4
        times = []
        events = []
        for n in notes:
            t, lane, hold = n.get('timeMs'), n.get('lane'), n.get('durationMs', 0)
            if not all(isinstance(x, int) and not isinstance(x, bool) for x in (t, lane, hold)):
                errors.append(f'{difficulty}: non-integer note fields'); continue
            if t < 0 or hold < 0 or t + hold > duration or not 0 <= lane <= 3:
                errors.append(f'{difficulty}: note out of bounds at {t}'); continue
            if t < lane_end[lane]:
                errors.append(f'{difficulty}: overlapping lane {lane} at {t}')
            lane_end[lane] = max(lane_end[lane], t + max(hold, 1))
            # Tap requires a finger at its instant; holds occupy their full length.
            events.extend([(t, 1), (t + max(hold, 1), -1)])
            times.append(t)
        if times != sorted(times):
            errors.append(f'{difficulty}: notes not sorted')
        fingers = 0
        for _, change in sorted(events):  # releases before simultaneous presses
            fingers += change
            if fingers > 2:
                errors.append(f'{difficulty}: more than two simultaneous fingers'); break
        # Flag an isolated extreme burst, independently of global chart density.
        for i in range(len(times)):
            j = i
            while j < len(times) and times[j] - times[i] < 1000:
                j += 1
            if j - i > 8:
                errors.append(f'{difficulty}: density exceeds 8 notes/second at {times[i]}'); break
    return errors


def prepare(source: Path, dest: Path, rows: list[dict], corrections: dict | None = None) -> dict:
    raw = source.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    samples = decode(source)
    duration_ms = int(round(len(samples) * 1000 / SAMPLE_RATE))
    meta = metadata(source)
    match = match_catalog(meta, rows)
    onsets, analysis = detect(samples)
    chart = {'title': meta['title'], 'artist': meta['artist'], 'audio': 'audio' + source.suffix.lower(),
             'sha256': digest, 'durationMs': duration_ms,
             'difficulties': {d: {'notes': make_notes(onsets, duration_ms, d)} for d in ('Easy', 'Normal', 'Hard')},
             'analysis': analysis}
    if match:
        chart['rank'] = int(match['rank'])
    # Explicit overrides are bound to the exact audio digest and may replace full
    # note lists or shift a song. Review overrides with the same validator.
    if corrections:
        if corrections.get('sha256') != digest:
            raise ValueError('correction fingerprint does not match audio')
        shift = int(corrections.get('offsetMs', 0))
        for d in ('Easy', 'Normal', 'Hard'):
            if d in corrections.get('difficulties', {}):
                chart['difficulties'][d]['notes'] = corrections['difficulties'][d]['notes']
            for note in chart['difficulties'][d]['notes']:
                note['timeMs'] += shift
    errors = validate_chart(chart)
    if errors:
        raise ValueError('; '.join(errors[:12]))
    dest.mkdir(parents=True, exist_ok=False)
    shutil.copyfile(source, dest / chart['audio'])
    (dest / 'chart.json').write_text(json.dumps(chart, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    return chart


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path, help='directory of local recordings, searched recursively')
    parser.add_argument('--output', type=Path, default=Path('music-pack.zip'))
    parser.add_argument('--catalog', type=Path, help='optional catalog JSON snapshot or CSV with rank,title,artist columns')
    parser.add_argument('--corrections', type=Path, help='directory of <SHA256>.json overrides')
    parser.add_argument('--report', type=Path, default=Path('import-report.json'))
    args = parser.parse_args()
    if not args.folder.is_dir():
        parser.error('folder must exist')
    rows = []
    if args.catalog:
        with args.catalog.open(newline='', encoding='utf-8-sig') as f:
            rows = json.load(f)['entries'] if args.catalog.suffix.lower() == '.json' else list(csv.DictReader(f))
    sources = sorted(p for p in args.folder.rglob('*') if p.is_file() and p.suffix.lower() in AUDIO_EXTS)
    successes, failures = [], []
    with tempfile.TemporaryDirectory(prefix='rhythm-pack-') as tmp:
        root = Path(tmp)
        seen = set()
        for path in sources:
            try:
                sha = hashlib.sha256(path.read_bytes()).hexdigest()
                if sha in seen:
                    raise ValueError('duplicate audio fingerprint')
                correction_file = args.corrections / (sha + '.json') if args.corrections else None
                correction = json.loads(correction_file.read_text(encoding='utf-8')) if correction_file and correction_file.exists() else None
                chart = prepare(path, root / sha[:20], rows, correction)
                seen.add(sha)
                successes.append({'file': str(path), 'title': chart['title'], 'artist': chart['artist'],
                                  'rank': chart.get('rank'), 'sha256': sha, 'analysis': chart['analysis']})
                print(f"Prepared: {chart['artist']} - {chart['title']} (review needed)")
            except (OSError, ValueError, KeyError, json.JSONDecodeError) as exc:
                failures.append({'file': str(path), 'reason': str(exc)})
                print(f'Failed: {path}: {exc}')
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(args.output, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=4) as z:
            for path in sorted(root.rglob('*')):
                if path.is_file():
                    z.write(path, path.relative_to(root).as_posix())
    report = {'prepared': successes, 'failed': failures, 'note': 'Automatic charts require listening review. Catalog matches are provisional; verify recording version and duration.'}
    args.report.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(f'{len(successes)} prepared, {len(failures)} failed. Pack: {args.output}; report: {args.report}')


if __name__ == '__main__':
    main()
