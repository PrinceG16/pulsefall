package com.example.pulsefall;

import android.content.Context;
import android.media.MediaMetadataRetriever;
import org.json.*;
import java.io.*;
import java.security.MessageDigest;
import java.util.*;
import java.util.zip.*;

/** Private offline song store. Packs contain chart.json and an audio file per directory. */
final class SongStore {
    static final class Song {
        final File dir, audio; final JSONObject chart;
        Song(File dir, File audio, JSONObject chart) {this.dir=dir;this.audio=audio;this.chart=chart;}
        String title(){return chart.optString("title","Untitled");}
        String artist(){return chart.optString("artist","Unknown artist");}
        String id(){return chart.optString("sha256");}
    }
    private final File root;
    SongStore(Context context) {root=new File(context.getFilesDir(),"songs"); root.mkdirs();}
    List<Song> list() {
        ArrayList<Song> result=new ArrayList<>(); File[] dirs=root.listFiles();
        if(dirs!=null) for(File dir:dirs) try {result.add(read(dir));} catch(Exception ignored) {}
        Collections.sort(result,(a,b)->{int ar=a.chart.optInt("rank",999999),br=b.chart.optInt("rank",999999); return ar!=br?Integer.compare(ar,br):a.title().compareToIgnoreCase(b.title());});
        return result;
    }
    static Song read(File dir) throws Exception {
        File json=new File(dir,"chart.json"); if(json.length()>5_000_000) throw new IOException("Chart too large");
        JSONObject chart=new JSONObject(readText(json)); String name=chart.optString("audio","");
        File audio=new File(dir,name); String parent=dir.getCanonicalPath()+File.separator;
        if(name.isEmpty() || !audio.getCanonicalPath().startsWith(parent) || !audio.isFile()) throw new IOException("Missing audio");
        return new Song(dir,audio,chart);
    }
    static String readText(File file) throws IOException {try(InputStream in=new FileInputStream(file); ByteArrayOutputStream out=new ByteArrayOutputStream()) {byte[] b=new byte[8192]; int n; while((n=in.read(b))!=-1) out.write(b,0,n); return out.toString("UTF-8");}}
    private static void checkInterrupted() throws InterruptedIOException {if(Thread.currentThread().isInterrupted())throw new InterruptedIOException("Import cancelled");}
    static String hash(File f) throws Exception {MessageDigest md=MessageDigest.getInstance("SHA-256"); try(InputStream in=new FileInputStream(f)) {byte[] b=new byte[32768];int n;while((n=in.read(b))!=-1) {checkInterrupted();md.update(b,0,n);}} StringBuilder s=new StringBuilder();for(byte b:md.digest())s.append(String.format(Locale.US,"%02x",b&255));return s.toString();}
    private static void validate(Song song) throws Exception {
        String expected=song.id(); if(!expected.matches("[a-fA-F0-9]{64}") || !hash(song.audio).equalsIgnoreCase(expected)) throw new IOException("Audio fingerprint does not match chart");
        long duration=song.chart.optLong("durationMs",-1); if(duration<=0) throw new IOException("Missing duration");
        MediaMetadataRetriever retriever=new MediaMetadataRetriever();
        try {retriever.setDataSource(song.audio.getAbsolutePath()); String d=retriever.extractMetadata(MediaMetadataRetriever.METADATA_KEY_DURATION); if(d==null || Math.abs(Long.parseLong(d)-duration)>2000) throw new IOException("Audio duration does not match chart");} finally {retriever.release();}
        JSONObject diffs=song.chart.optJSONObject("difficulties"); if(diffs==null) throw new IOException("No difficulty charts");
        for(String level:new String[]{"Easy","Normal","Hard"}) {
            JSONObject chart=diffs.optJSONObject(level); JSONArray notes=chart==null?null:chart.optJSONArray("notes"); if(notes==null || notes.length()==0) throw new IOException("Missing "+level+" notes");
            long[] end={-1,-1,-1,-1}; long last=-1; ArrayList<long[]> active=new ArrayList<>();
            for(int i=0;i<notes.length();i++) {JSONObject n=notes.getJSONObject(i); long at=n.getLong("timeMs"), length=n.optLong("durationMs",0); int lane=n.getInt("lane");
                if(lane<0 || lane>3 || at<0 || length<0 || at+length>duration || at<last || at<end[lane]) throw new IOException("Invalid or overlapping notes in "+level);
                for(Iterator<long[]> it=active.iterator();it.hasNext();) if(it.next()[0]<=at) it.remove(); if(active.size()>=2) throw new IOException("More than two simultaneous fingers in "+level);
                active.add(new long[]{at+Math.max(1,length)}); end[lane]=at+Math.max(1,length);last=at;
            }
        }
    }
    int importZip(InputStream input,File cache) throws Exception {
        File temp=new File(cache,"import-"+System.nanoTime()); if(!temp.mkdirs()) throw new IOException("Cannot prepare import");
        try {
            long total=0; int files=0;
            try(ZipInputStream zip=new ZipInputStream(new BufferedInputStream(input))) {ZipEntry e;byte[] b=new byte[32768];
                while((e=zip.getNextEntry())!=null) {
                    checkInterrupted();
                    File target=new File(temp,e.getName()); if(!target.getCanonicalPath().startsWith(temp.getCanonicalPath()+File.separator)) throw new IOException("Invalid pack path");
                    if(e.isDirectory()) {if(!target.mkdirs() && !target.isDirectory()) throw new IOException("Cannot extract folder");continue;}
                    if(++files>2000) throw new IOException("Too many files in pack"); target.getParentFile().mkdirs();
                    try(OutputStream out=new BufferedOutputStream(new FileOutputStream(target))) {int n;while((n=zip.read(b))!=-1) {checkInterrupted();total+=n;if(total>2_000_000_000L) throw new IOException("Pack too large");out.write(b,0,n);}}
                }
            }
            ArrayList<File> charts=new ArrayList<>();findCharts(temp,charts); int count=0; ArrayList<String> failures=new ArrayList<>();
            for(File f:charts) try {checkInterrupted();Song s=read(f.getParentFile());validate(s); try(AudioClock decoded=AudioClock.decodeCached(s.audio,cache,s.id())) { if(Math.abs(decoded.durationMs()-s.chart.optLong("durationMs"))>2000) throw new IOException("Decoded duration does not match chart"); } File dest=new File(root,s.id().toLowerCase(Locale.US));
                if(!dest.exists()) {File staging=new File(root,"staging-"+System.nanoTime()); if(!staging.mkdirs()) throw new IOException("Cannot create song folder");
                    try {copy(s.audio,new File(staging,"audio")); JSONObject saved=new JSONObject(s.chart.toString()); saved.put("audio","audio");try(OutputStream o=new FileOutputStream(new File(staging,"chart.json"))) {o.write(saved.toString().getBytes("UTF-8"));} if(!staging.renameTo(dest)) throw new IOException("Cannot save song");} finally {delete(staging);}}
                count++;
            } catch(Exception ex) {checkInterrupted();failures.add(f.getParentFile().getName()+": "+ex.getMessage());}
            if(!failures.isEmpty()) throw new IOException(count+" imported; "+failures.size()+" rejected. "+failures.get(0));
            if(count==0) throw new IOException("No chart.json files in pack"); return count;
        } finally {delete(temp);}
    }
    private static void findCharts(File d,List<File> result) {File[] fs=d.listFiles();if(fs!=null) for(File f:fs) {if(f.isDirectory())findCharts(f,result);else if(f.getName().equals("chart.json"))result.add(f);}}
    private static void copy(File src,File dst) throws IOException {try(InputStream in=new FileInputStream(src);OutputStream out=new FileOutputStream(dst)){byte[] b=new byte[32768];int n;while((n=in.read(b))!=-1){checkInterrupted();out.write(b,0,n);}}}
    private static void delete(File f) {if(f.isDirectory()){File[] fs=f.listFiles();if(fs!=null)for(File c:fs)delete(c);}f.delete();}
}
