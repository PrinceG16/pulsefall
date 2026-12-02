"""Check that missing, interrupted, or mismatched decoded-cache entries are rejected."""
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
HARNESS='''package com.example.pulsefall;
import java.io.*;
import java.nio.file.*;
public class PcmCacheHarness {
  static void meta(File f,String hash,int rate,int channels,long bytes) throws IOException {
    try(DataOutputStream d=new DataOutputStream(new FileOutputStream(f))){d.writeUTF(hash);d.writeInt(rate);d.writeInt(channels);d.writeLong(bytes);}
  }
  public static void main(String[] args) throws Exception {
    File dir=Files.createTempDirectory("pcm-test").toFile(), pcm=new File(dir,"a.pcm"), meta=new File(dir,"a.meta");
    Files.write(pcm.toPath(),new byte[400]);
    if(PcmCacheRecord.read(pcm,meta,"abc")!=null)throw new AssertionError("uncommitted cache accepted");
    meta(meta,"abc",48000,2,400);
    PcmCacheRecord ok=PcmCacheRecord.read(pcm,meta,"abc");
    if(ok==null||ok.frames!=100||ok.sampleRate!=48000||ok.channels!=2)throw new AssertionError("valid cache rejected");
    if(PcmCacheRecord.read(pcm,meta,"other")!=null)throw new AssertionError("wrong fingerprint accepted");
    try(RandomAccessFile f=new RandomAccessFile(pcm,"rw")){f.setLength(396);}
    if(PcmCacheRecord.read(pcm,meta,"abc")!=null)throw new AssertionError("truncated audio accepted");
    meta(meta,"abc",48000,3,396);
    if(PcmCacheRecord.read(pcm,meta,"abc")!=null)throw new AssertionError("unsupported channels accepted");
    Files.write(meta.toPath(),new byte[]{0,9});
    if(PcmCacheRecord.read(pcm,meta,"abc")!=null)throw new AssertionError("partial marker accepted");
  }
}'''

class PcmCacheTest(unittest.TestCase):
    def test_commit_marker_and_fingerprint(self):
        with tempfile.TemporaryDirectory() as td:
            source=Path(td)/'PcmCacheHarness.java';source.write_text(HARNESS)
            implementation=ROOT/'app/src/main/java/com/example/pulsefall/PcmCacheRecord.java'
            subprocess.run(['java','-m','jdk.compiler/com.sun.tools.javac.Main','-d',td,str(source),str(implementation)],check=True)
            subprocess.run(['java','-cp',td,'com.example.pulsefall.PcmCacheHarness'],check=True)

if __name__=='__main__':unittest.main()
