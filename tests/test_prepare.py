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

if __name__ == '__main__':
    unittest.main()
