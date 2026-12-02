# Pulsefall

Pulsefall is a portrait four-lane Android rhythm game. It includes a CC0 recording of Beethoven's *Für Elise*, and can download a prepared pack with Vance Joy's *Riptide* (ranked #16 in the saved Spotify catalog). Each has three automatically generated charts. It also includes tools for preparing a ZIP of locally held audio.

## Current status and limitations

This is **not yet the complete, playtested game requested in the brief**. The prepared charts passed structural checks, but have not been listening-reviewed or playtested. The generator detects attacks, estimates tempo, and conservatively suggests holds and repeated rhythmic shapes; it does not transcribe melody or produce authored charts. The downloadable *Riptide* recording fully decoded and was matched against an album preview, but its Android gameplay is not yet verified. The remaining ranked recordings have not been validated as playable. [The unresolved list](catalog/UNRESOLVED.md) and [attempt report](catalog/ATTEMPT.md) describe the evidence and remaining gaps.

The Android presentation clock and touch judge are implemented, but no physical-device latency or drift has been measured and no complete song has been playtested. An earlier two-song build installed on an Android 8 software emulator, imported both recordings, and rendered the *Für Elise* game screen with airplane mode enabled. The emulator had audio disabled, so this did not verify audible output or timing feel. JVM tests with a simulated clock are not Android or acoustic measurements. The pack generator runs on a computer and the phone imports the resulting ZIP; it does not analyze a folder directly on the phone.

## Build

The project targets Android 6.0 / API 23 and newer, with Java 17, Android Gradle Plugin 8.7.3, Gradle 8.10.2 and Android SDK 35. Set up an Android SDK, then build with the pinned Gradle wrapper:

```sh
./gradlew assembleDebug
```

For a release, provide a persistent signing identity outside the repository via `PULSEFALL_KEYSTORE`, `PULSEFALL_STORE_PASSWORD`, `PULSEFALL_KEY_ALIAS`, and `PULSEFALL_KEY_PASSWORD`, then run `./gradlew assembleRelease`. Keep the keystore and passwords backed up securely: updates must use the same signing key. A release built without those variables is unsigned. Never commit signing credentials.

## Music and catalog

See [music preparation](tools/README.md) for dependencies, local folder preparation, corrections, licensing and import instructions. The bundled starter is [V. Gao's CC0 performance](https://commons.wikimedia.org/wiki/File:FurElise.ogg). The downloadable pack contains [Big Beat Records' recording of *Riptide*](https://soundcloud.com/wearebigbeat/vance-joy-riptide), which the project owner confirmed permission to redistribute. `python3 catalog/refresh.py` retrieves a new dated Kworb snapshot; it does not download recordings. Discovery is optional and requires `yt-dlp` and FFmpeg; see `python3 catalog/discover.py --help` and its limitations above.

## Checks

```sh
python3 -m unittest discover -s tests -p 'test_*.py'
python3 -m unittest discover -s catalog/tests -p 'test_*.py'
```

The JVM harness runs the actual `GameView` judge against a simulated timeline and stub Android UI. It covers boundary judgments, simultaneous fingers, holds, delayed touch dispatch and simulated frame rates. It does not validate Android event delivery, audio presentation timestamps, acoustic output, real playback drift, or device performance.
