# Local music preparation

The app imports a ZIP containing one directory per track. Each directory has `chart.json` and the audio file named by that JSON. The audio must be present locally; this tool does not download recordings or bypass streaming services. Use files you are entitled to keep and use.

Requires Python 3.11+, NumPy, FFmpeg, and FFprobe. NumPy is pinned in `tools/requirements.txt`. On a machine with those installed:

```sh
python3 -m pip install -r tools/requirements.txt
python3 tools/prepare.py /path/to/music --output music-pack.zip --report import-report.json
```

Copy `music-pack.zip` to the Android device and select it in the app's import flow. The command recursively finds supported files, reads title/artist tags (or `Artist - Title` filenames), fully decodes each audio stream, computes the SHA-256 of the exact file, generates charts, validates them and packages valid entries. The report contains failures and analysis warnings. Supplying `--catalog catalog/snapshot.json` (or a CSV with `rank,title,artist`) labels close title-and-artist matches with a rank. This match is provisional: it does not establish that the recording is the ranked studio version. Check the version, artist, duration, and full decoded audio yourself before counting it as verified. Existing archives are overwritten by the command.

The detector uses spectral-flux attacks and a global autocorrelation tempo estimate. Charts are an **automatic starting point for listening review**, not vocal transcription or authored maps. The detector uses conservative sustained-pitch candidates to make some holds and matches repeated rhythmic fragments to reuse lane patterns. It does not separate vocals, identify downbeats or sections, recognize a chorus, or automatically generate chords. It can miss or misread held phrases in polyphonic recordings. A low confidence is flagged. Even a high confidence is not proof that the map follows the music. Timing can be affected by analysis window and codec priming. Review the intro, repeated hook, and ending against the exact packaged audio and adjust by ear.

For a difficult recording, pass `--corrections /path/to/corrections`. Put `<audio-sha256>.json` there, for example:

```json
{
  "sha256": "the full audio SHA-256",
  "offsetMs": -20,
  "difficulties": {
    "Easy": [{"timeMs": 1250, "lane": 0, "durationMs": 0},
             {"timeMs": 1800, "lane": 2, "durationMs": 900}]
  }
}
```

Any provided difficulty replaces its generated note list; missing difficulties remain generated. The optional offset applies to all difficulties after replacement. `durationMs: 0` is a tap; a positive duration is a hold. Lists must be sorted. The validator rejects notes outside the recording, overlaps on the same lane (including taps inside holds), more than two simultaneously occupied fingers, bursts above eight note starts per second, and extreme two-second density spikes relative to active windows. All three difficulties must contain notes. It does not replace a real playtest.

Run preparation tests with `python3 -m unittest discover -s tests -p 'test_prepare.py' -v`. The synthetic click test checks initial silence, known click locations, a tempo change and offbeats; other tests exercise held tones versus broadband noise, repeated rhythmic motifs, level density, fingerprints, invalid audio, catalog matching, and structural chart rejection. These are preparation tests, not Android audio latency or physical device measurements.

## Starter and release pack

The offline starter is Ludwig van Beethoven's **Für Elise**, performed by V. Gao, from [Wikimedia Commons](https://commons.wikimedia.org/wiki/File:FurElise.ogg). The Commons page identifies the recording as CC0. It is a demonstration track, not a Spotify top-100 recording. The downloaded Ogg was remuxed with FFmpeg `-c copy` to add metadata; the remux is the actual file fingerprinted and analyzed. Both source and remux decode to the same signed 16-bit PCM SHA-256 `b76bb8ff0a6f8e0c1e633b736967bf703c5141f0f8a1f5175c33959e0bb24ff7`. Its complete decoded duration is 176.587 seconds. The included maps are generated, structurally validated, and not yet listening-reviewed or playtested.

The separate release music pack includes **Riptide** by Vance Joy (catalog rank 16), sourced from the [Big Beat Records SoundCloud upload](https://soundcloud.com/wearebigbeat/vance-joy-riptide). The user confirmed permission to redistribute this recording. The exact bundled file is 204.336 seconds decoded and SHA-256 `490067f88952d26fd5bf0fcf5ca2cb777f28ad62a12dfd46ac45b5c3807b40c9`. Download `music-pack.zip` from the GitHub Release, then import it in the app; the APK itself contains only Für Elise. The analysis placed its tempo at the search boundary, so its half/double-tempo ambiguity and generated maps need listening review.
