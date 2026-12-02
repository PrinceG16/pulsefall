package com.example.pulsefall;

import java.io.DataInputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.IOException;

/** Validate the metadata commit marker before using a decoded audio cache file. */
final class PcmCacheRecord {
    final int sampleRate, channels;
    final long frames;
    private PcmCacheRecord(int sampleRate,int channels,long frames) {this.sampleRate=sampleRate;this.channels=channels;this.frames=frames;}
    static PcmCacheRecord read(File pcm,File meta,String fingerprint) {
        try(DataInputStream in=new DataInputStream(new FileInputStream(meta))) {
            if(!fingerprint.equals(in.readUTF())) return null;
            int rate=in.readInt(),chans=in.readInt();long bytes=in.readLong();
            if(rate<8000||rate>192000||chans<1||chans>2||bytes<=0||bytes%(2L*chans)!=0||pcm.length()!=bytes)return null;
            return new PcmCacheRecord(rate,chans,bytes/(2L*chans));
        } catch(IOException ignored) {return null;}
    }
}
