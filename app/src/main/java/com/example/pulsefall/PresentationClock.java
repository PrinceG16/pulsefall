package com.example.pulsefall;

/** Math shared by the AudioTrack clock and its device-independent tests. */
final class PresentationClock {
    private PresentationClock() {}

    static long frameAt(long anchorFrame, long anchorNanos, long eventNanos,
                        int sampleRate, long submittedFrames, long totalFrames) {
        long delta = eventNanos - anchorNanos;
        long frames = anchorFrame + (delta / 1_000_000_000L) * sampleRate
                + (delta % 1_000_000_000L) * sampleRate / 1_000_000_000L;
        return Math.max(0, Math.min(Math.min(submittedFrames, totalFrames), frames));
    }
}
