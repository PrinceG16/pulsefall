# Pulsefall

Pulsefall is an offline, portrait four-lane Android rhythm-game prototype. It includes a full CC0 recording of Beethoven's *Für Elise* as a starter, three automatically generated charts, and tools for preparing a ZIP of locally held audio. The starter is not part of the Spotify top 100.

## Current status and limitations

This is **not yet the complete, playtested game requested in the brief**. The starter's charts passed structural checks, but have not been listening-reviewed or playtested. The generator detects attacks and estimates tempo; it does not yet transcribe melody, detect sections or generate authored holds and chords. The Kworb snapshot contains 100 ranked tracks, but **0/100** have validated playable recordings. YouTube access failed in this environment; only the first ranked track was actually attempted. [The unresolved list](catalog/UNRESOLVED.md) names all entries and [the attempt report](catalog/ATTEMPT.md) records what was checked. The discovery script currently searches Topic candidates only, without the requested alternate-source fallback.

The Android presentation clock and touch judge are implemented, but no physical-device latency or drift has been measured and no complete song has been playtested. JVM tests with a simulated clock are not Android or acoustic measurements. The pack generator runs on a computer and the phone imports the resulting ZIP; it does not analyze a folder directly on the phone.

## Build

The project targets Android 6.0 / API 23 and newer, with Java 17, Android Gradle Plugin 8.7.3, Gradle 8.10.2 and Android SDK 35. Set up an Android SDK, then build with the pinned Gradle wrapper:

```sh
./gradlew assembleDebug
```

For a release, provide a persistent signing identity outside the repository via `PULSEFALL_KEYSTORE`, `PULSEFALL_STORE_PASSWORD`, `PULSEFALL_KEY_ALIAS`, and `PULSEFALL_KEY_PASSWORD`, then run `./gradlew assembleRelease`. Keep the keystore and passwords backed up securely: updates must use the same signing key. A release built without those variables is unsigned. Never commit signing credentials.

## Music and catalog

See [music preparation](tools/README.md) for dependencies, local folder preparation, corrections, licensing and import instructions. The bundled recording is [V. Gao's CC0 performance](https://commons.wikimedia.org/wiki/File:FurElise.ogg). `python3 catalog/refresh.py` retrieves a new dated Kworb snapshot; it does not download recordings. Discovery is optional and requires `yt-dlp` and FFmpeg; see `python3 catalog/discover.py --help` and its limitations above.

## Checks

```sh
python3 -m unittest discover -s tests -p 'test_*.py'
python3 -m unittest discover -s catalog/tests -p 'test_*.py'
```

The JVM harness runs the actual `GameView` judge against a simulated timeline and stub Android UI. It covers boundary judgments, simultaneous fingers, holds, delayed touch dispatch and simulated frame rates. It does not validate Android event delivery, audio presentation timestamps, acoustic output, real playback drift, or device performance.
