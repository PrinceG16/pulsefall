import hashlib
import importlib.util
import json
import tempfile
import unittest
import wave
from pathlib import Path

import numpy as np

spec = importlib.util.spec_from_file_location('prepare', Path(__file__).resolve().parents[1] / 'tools' / 'prepare.py')
p = importlib.util.module_from_spec(spec)
spec.loader.exec_module(p)


def fixture(path):
    # Initial silence, tempo change, and offbeat accents, all with known times.
    rate = p.SAMPLE_RATE
    signal = np.zeros(rate * 8, dtype=np.float32)
    clicks = [1000, 1500, 2000, 2250, 2500, 3000, 3330, 3660, 3990, 4320, 4650, 4980, 5310, 5640, 5970, 6300]
    for ms in clicks:
        i = ms * rate // 1000
        # short pitched burst has an unambiguous leading edge
        t = np.arange(320) / rate
        signal[i:i + len(t)] += .6 * np.sin(2 * np.pi * 1000 * t) * np.exp(-t * 150)
    with wave.open(str(path), 'wb') as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(rate)
        w.writeframes((signal * 32767).astype('<i2').tobytes())
    return clicks


class PreparationTests(unittest.TestCase):
    def test_decoding_onsets_silence_and_tempo_change(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'Test Artist - Test Track.wav'
            expected = fixture(path)
            samples = p.decode(path)
            self.assertEqual(len(samples), 8 * p.SAMPLE_RATE)
            found, info = p.detect(samples)
            times = [t for t, _ in found]
            self.assertTrue(all(abs(min(times, key=lambda t: abs(t - x)) - x) <= 30 for x in expected), times)
            self.assertFalse(any(t < 900 for t in times))
            self.assertGreater(info['onsetCount'], 0)

    def test_prepare_is_deterministic_and_bound_to_audio(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root / 'Artist - Title.wav'
            fixture(path)
            a = p.prepare(path, root / 'a', [])
            b = p.prepare(path, root / 'b', [])
            self.assertEqual(a, b)
            self.assertEqual(a['sha256'], hashlib.sha256(path.read_bytes()).hexdigest())
            self.assertEqual(p.validate_chart(a), [])
            with self.assertRaisesRegex(ValueError, 'fingerprint'):
                p.prepare(path, root / 'c', [], {'sha256': 'wrong'})

    def test_validation_rejects_overlap_extra_fingers_and_out_of_bounds(self):
        base = {'durationMs': 3000, 'difficulties': {d: {'notes': [
            {'timeMs': 100, 'lane': 0, 'durationMs': 1000},
            {'timeMs': 200, 'lane': 0, 'durationMs': 0},
            {'timeMs': 500, 'lane': 1, 'durationMs': 0},
            {'timeMs': 500, 'lane': 2, 'durationMs': 0},
            {'timeMs': 2900, 'lane': 3, 'durationMs': 200},
        ]} for d in ('Easy', 'Normal', 'Hard')}}
        errors = ' '.join(p.validate_chart(base))
        self.assertIn('overlapping', errors)
        self.assertIn('more than two', errors)
        self.assertIn('out of bounds', errors)

    def test_ambiguous_or_mismatched_artist_is_not_ranked(self):
        rows = [{'rank': '1', 'title': 'Same Name', 'artist': 'Artist One'},
                {'rank': '2', 'title': 'Same Name', 'artist': 'Artist Two'}]
        self.assertIsNone(p.match_catalog({'title': 'Same Name', 'artist': 'Unknown artist'}, rows))
        self.assertIsNone(p.match_catalog({'title': 'Same Name', 'artist': 'Elsewhere'}, rows))
        self.assertEqual(p.match_catalog({'title': 'Same Name', 'artist': 'Artist One'}, rows)['rank'], '1')

    def test_corrupt_audio_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'bad.wav'
            path.write_bytes(b'not audio')
            with self.assertRaisesRegex(ValueError, 'decode failed'):
                p.decode(path)

    def test_sustained_tone_produces_hold_without_filling_the_rest(self):
        rate = p.SAMPLE_RATE
        samples = np.zeros(rate * 5, dtype=np.float32)
        for start_ms, frequency in ((1000, 440), (3000, 660)):
            t = np.arange(rate) / rate
            start = start_ms * rate // 1000
            samples[start:start + rate] = .3 * np.sin(2 * np.pi * frequency * t)
        onsets, _ = p.detect(samples)
        holds = p.detect_sustains(samples, onsets)
        # The held tones stop at 2s and 4s, with rests after them. No numerical
        # flux ripples within a steady tone may become spurious attacks.
        self.assertEqual(len(holds), 2)
        for expected_start in (1000, 3000):
            start = min(holds, key=lambda v: abs(v - expected_start))
            self.assertLessEqual(abs(start - expected_start), 30)
            self.assertGreaterEqual(holds[start], 700)
            self.assertLessEqual(start + holds[start], expected_start + 1000)
        self.assertFalse(any(1100 < t < 1900 or 3100 < t < 3900 for t, _ in onsets))
        notes = p.make_notes(onsets, 5000, 'Normal', holds)
        self.assertEqual(sum(n['durationMs'] > 0 for n in notes), 2)

    def test_broadband_noise_does_not_become_a_pitched_hold(self):
        rng = np.random.default_rng(17)
        samples = np.zeros(p.SAMPLE_RATE * 3, dtype=np.float32)
        samples[p.SAMPLE_RATE:2 * p.SAMPLE_RATE] = rng.normal(0, .15, p.SAMPLE_RATE)
        self.assertEqual(p.detect_sustains(samples, [(1000, 1), (2000, 1)]), {})

    def test_repeated_rhythm_reuses_lanes_despite_offset_in_sequence(self):
        # The two four-note fragments have identical rhythm but occur at
        # different indexes, so a fixed repeating lane cycle is insufficient.
        times = [500, 770, 1250, 1580, 2130, 3000, 3200, 3600, 3900,
                 4800, 5500, 5700, 6100, 6400]
        notes = [{'timeMs': t, 'lane': 0, 'durationMs': 0} for t in times]
        self.assertGreaterEqual(p.apply_motifs(notes), 1)
        self.assertEqual([n['lane'] for n in notes[5:9]], [n['lane'] for n in notes[10:14]])

    def test_difficulty_levels_select_progressively_more_attacks(self):
        onsets = [(500 + i * 150, 1.0 + (i % 5)) for i in range(30)]
        counts = [len(p.make_notes(onsets, 6000, d)) for d in ('Easy', 'Normal', 'Hard')]
        self.assertLess(counts[0], counts[1])
        self.assertLess(counts[1], counts[2])

    def test_abrupt_density_spike_is_reported(self):
        times = [100, 2100, 4100, 6100, 8100] + [10000 + 200 * i for i in range(9)]
        notes = [{'timeMs': t, 'lane': i % 4, 'durationMs': 0} for i, t in enumerate(times)]
        chart = {'durationMs': 13000, 'difficulties': {d: {'notes': notes} for d in ('Easy', 'Normal', 'Hard')}}
        self.assertIn('abrupt density spike', ' '.join(p.validate_chart(chart)))

if __name__ == '__main__':
    unittest.main()
