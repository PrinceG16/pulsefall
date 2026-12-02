# Ranked catalog and discovery

`kworb-top100.json` is a dated snapshot of the first 100 rows by cumulative streams on [Kworb](https://kworb.net/spotify/songs.html). `streams` are the values at retrieval time; `source_sha256` fingerprints the downloaded HTML. Rank, title and artist are copied as shown by Kworb, which may not list every featured artist. The app's copy is `app/src/main/assets/catalog.json`.

Refresh on a machine with Internet access:

```sh
python3 catalog/refresh.py
cp catalog/kworb-top100.json app/src/main/assets/catalog.json
```

A malformed or short source table fails closed, rather than replacing the previous snapshot. `--html path` supports offline testing with a previously fetched source. The timestamp is when the script processed the page, which is only a retrieval timestamp when fetching online.

To attempt acquisition, install `yt-dlp`, `ffmpeg`, and `ffprobe`, and run:

```sh
python3 catalog/discover.py --output /path/to/recordings
# Or test rank 1 only: add --rank 1
```

Discovery uses independent iTunes catalog metadata for an exact artist/title album-track duration and seeks an exact distributor-supplied artist Topic upload. It avoids previews, variants, and mismatched durations, and requires the complete downloaded audio to decode. Conservative matching can reject genuine songs, and matching duration and text alone cannot establish recording identity; review files manually before treating them as the studio recording. The output report distinguishes acquired audio from unresolved entries. It never asserts a song is playable; a matching chart must separately pass validation. Provide your own files where automated discovery cannot access a source.

In this environment, attempts to reach YouTube and YouTube Music failed with CONNECT 403. Apple catalog metadata was reachable and returned a full-track duration plus a short preview for Blinding Lights, but that preview cannot substitute for the full song. See `UNRESOLVED.md` for every ranked entry. The current 0/100 figure is an acquisition/validation result, not a claim that the recordings cannot be found elsewhere.
