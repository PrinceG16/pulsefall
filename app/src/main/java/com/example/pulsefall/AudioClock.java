package com.example.pulsefall;

import android.media.*;
import android.os.SystemClock;
import java.io.*;
import java.nio.ByteBuffer;

/** Decode before play, then use AudioTrack's presentation timestamp as the game clock. */
final class AudioClock implements AutoCloseable {
    private final File pcm;
    private final int sampleRate, channels;
    private final long frameCount;
    private AudioTrack track;
    private Thread writer;
    private volatile boolean closed, playing;
    private volatile long frozenFrames;
    private volatile long submittedBytes;

    private AudioClock(File pcm, int sampleRate, int channels, long frames) {
        this.pcm=pcm; this.sampleRate=sampleRate; this.channels=channels; this.frameCount=frames;
    }
    static AudioClock decode(File source, File cache) throws IOException {
        MediaExtractor extractor=new MediaExtractor(); MediaCodec codec=null;
        File pcm=File.createTempFile("song-", ".pcm", cache);
        boolean success=false;
        try {
            extractor.setDataSource(source.getAbsolutePath());
            int index=-1; MediaFormat input=null;
            for (int i=0;i<extractor.getTrackCount();i++) {
                MediaFormat f=extractor.getTrackFormat(i);
                if (f.getString(MediaFormat.KEY_MIME).startsWith("audio/")) { index=i; input=f; break; }
            }
            if(index<0) throw new IOException("No audio track");
            extractor.selectTrack(index);
            codec=MediaCodec.createDecoderByType(input.getString(MediaFormat.KEY_MIME));
            codec.configure(input,null,null,0); codec.start();
            int rate=input.getInteger(MediaFormat.KEY_SAMPLE_RATE), chans=input.getInteger(MediaFormat.KEY_CHANNEL_COUNT);
            if(chans<1 || chans>2) throw new IOException("Only mono or stereo audio is supported");
            boolean inDone=false,outDone=false; MediaCodec.BufferInfo info=new MediaCodec.BufferInfo();
            try (OutputStream out=new BufferedOutputStream(new FileOutputStream(pcm))) {
                while(!outDone) {
                    if(!inDone) {
                        int ix=codec.dequeueInputBuffer(10000);
                        if(ix>=0) { ByteBuffer b=codec.getInputBuffer(ix); b.clear(); int n=extractor.readSampleData(b,0);
                            if(n<0) {codec.queueInputBuffer(ix,0,0,0,MediaCodec.BUFFER_FLAG_END_OF_STREAM); inDone=true;}
                            else {codec.queueInputBuffer(ix,0,n,extractor.getSampleTime(),0); extractor.advance();}
                        }
                    }
                    int ix=codec.dequeueOutputBuffer(info,10000);
                    if(ix==MediaCodec.INFO_OUTPUT_FORMAT_CHANGED) {
                        MediaFormat f=codec.getOutputFormat(); rate=f.getInteger(MediaFormat.KEY_SAMPLE_RATE); chans=f.getInteger(MediaFormat.KEY_CHANNEL_COUNT);
                        if(chans<1 || chans>2) throw new IOException("Only mono or stereo audio is supported");
                        if(f.containsKey(MediaFormat.KEY_PCM_ENCODING) && f.getInteger(MediaFormat.KEY_PCM_ENCODING)!=AudioFormat.ENCODING_PCM_16BIT) throw new IOException("Unsupported decoded PCM format");
                    } else if(ix>=0) {
                        ByteBuffer b=codec.getOutputBuffer(ix); if(info.size>0) {b.position(info.offset); b.limit(info.offset+info.size); byte[] bytes=new byte[info.size]; b.get(bytes); out.write(bytes);}
                        outDone=(info.flags & MediaCodec.BUFFER_FLAG_END_OF_STREAM)!=0; codec.releaseOutputBuffer(ix,false);
                    }
                }
            }
            long frames=pcm.length()/(2L*chans); if(frames<=0) throw new IOException("Audio decoded to silence or no frames");
            success=true; return new AudioClock(pcm,rate,chans,frames);
        } catch (RuntimeException e) {throw new IOException("Could not decode audio",e);}
        finally {extractor.release(); if(codec!=null) {try {codec.stop();} catch(Exception ignored) {} codec.release();} if(!success) pcm.delete();}
    }
    synchronized void start() throws IOException {
        if(track!=null) {resume(); return;}
        int channel=channels==1?AudioFormat.CHANNEL_OUT_MONO:AudioFormat.CHANNEL_OUT_STEREO;
        int min=AudioTrack.getMinBufferSize(sampleRate,channel,AudioFormat.ENCODING_PCM_16BIT);
        if(min<=0) throw new IOException("Audio output unavailable");
        track=new AudioTrack(new AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_GAME).setContentType(AudioAttributes.CONTENT_TYPE_MUSIC).build(),
                new AudioFormat.Builder().setSampleRate(sampleRate).setChannelMask(channel).setEncoding(AudioFormat.ENCODING_PCM_16BIT).build(),
                Math.max(min, sampleRate*channels*2/4), AudioTrack.MODE_STREAM, AudioManager.AUDIO_SESSION_ID_GENERATE);
        if(track.getState()!=AudioTrack.STATE_INITIALIZED) throw new IOException("Audio output unavailable");
        track.play(); playing=true;
        // Keep a stable reference: close() can clear the field while a blocking
        // write is returning on this thread.
        final AudioTrack output=track;
        writer=new Thread(() -> { try(InputStream in=new BufferedInputStream(new FileInputStream(pcm))) {
            byte[] b=new byte[8192]; int n; while(!closed && (n=in.read(b))!=-1) {int pos=0; while(!closed && pos<n) {int w=output.write(b,pos,n-pos); if(w<0) return; if(w==0) {try {Thread.sleep(5);} catch(InterruptedException ignored) {}} else {pos+=w; submittedBytes+=w;}}}
        } catch(IOException | IllegalStateException ignored) { /* Output may be released while closing. */ } },"song-audio"); writer.start();
    }
    synchronized long positionMs() {
        if(track==null) return 0;
        long frames;
        if(!playing) frames=frozenFrames;
        else {
            AudioTimestamp stamp=new AudioTimestamp();
            if(track.getTimestamp(stamp)) {
                frames=stamp.framePosition + Math.max(0,System.nanoTime()-stamp.nanoTime)*sampleRate/1000000000L;
            } else frames=track.getPlaybackHeadPosition() & 0xffffffffL;
            // Extrapolating a stale timestamp through an underrun must not
            // advance the game beyond the audio submitted to the device.
            frames=Math.min(Math.min(frameCount,submittedBytes/(2L*channels)),Math.max(0,frames));
        }
        return frames*1000L/sampleRate;
    }
    long durationMs() {return frameCount*1000L/sampleRate;}
    boolean isPlaying() {return playing;}
    synchronized void pause() {if(track!=null && playing) {frozenFrames=positionMs()*sampleRate/1000L; track.pause(); playing=false;}}
    synchronized void resume() {if(track!=null && !playing && !closed) {track.play(); playing=true;}}
    @Override public synchronized void close() {closed=true; playing=false; if(track!=null) {try {track.pause();track.flush();track.stop();} catch(Exception ignored) {} track.release(); track=null;} pcm.delete();}
}
