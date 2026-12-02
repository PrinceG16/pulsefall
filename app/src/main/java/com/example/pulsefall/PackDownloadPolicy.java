package com.example.pulsefall;

import java.io.IOException;
import java.net.URL;
import java.util.Locale;

/** Constraints on the fixed GitHub release pack and its redirects. */
final class PackDownloadPolicy {
    static final long MAX_BYTES=2_000_000_000L;
    private PackDownloadPolicy() {}
    static boolean allowed(URL url) {
        String host=url.getHost().toLowerCase(Locale.ROOT);
        return url.getProtocol().equalsIgnoreCase("https") && url.getUserInfo()==null
                && (url.getPort()==-1 || url.getPort()==443)
                && (host.equals("github.com") || host.equals("githubusercontent.com")
                    || host.endsWith(".githubusercontent.com"));
    }
    static URL redirect(URL from,String location,int count) throws IOException {
        if(location==null || count>5)throw new IOException("Too many or invalid redirects");
        URL next=new URL(from,location);
        if(!allowed(next))throw new IOException("Unexpected download address");
        return next;
    }
    static void checkStatus(int code) throws IOException {
        if(code!=200)throw new IOException("Download returned HTTP "+code);
    }
    static void checkSize(long bytes) throws IOException {
        if(bytes>MAX_BYTES)throw new IOException("Music pack is too large");
    }
}
