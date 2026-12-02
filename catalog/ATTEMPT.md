# Recording discovery attempt

On 2026-12-02, the Kworb ranking was retrieved successfully. For the first ranked song, The Weeknd — Blinding Lights, the iTunes search returned an exact artist/title entry with a duration of 200.046 seconds and an audio preview. The preview is not a full recording and was not packaged.

After installing `yt-dlp` 2026.11.23 temporarily, running `python3 catalog/discover.py --rank 1 --output /tmp/rhythm-discovery-installed` reached its YouTube Topic search but failed: `Tunnel connection failed: 403 Forbidden`. Direct connections to `youtube.com`, `music.youtube.com`, and `youtu.be` also failed with CONNECT 403. No audio was downloaded, decoded, charted, or playtested. Other entries were not individually searched. See `UNRESOLVED.md`.

The current discovery tool checks only Topic-channel candidates; it does not yet perform the requested automatic fallback to other credible full-recording sources. Its conservative exact metadata check will also exclude some legitimate artist collaborations and alternate metadata. Successful future downloads still need human recording-identity review and matching chart validation.
