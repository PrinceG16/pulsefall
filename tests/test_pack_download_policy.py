"""Check network download policy without depending on a live release."""
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
HARNESS = '''package com.example.pulsefall;
import java.net.URL;
import java.io.IOException;
public class PackDownloadPolicyHarness {
  interface Action {void run() throws Exception;}
  static void reject(Action a) throws Exception {try{a.run();throw new AssertionError("expected rejection");}catch(IOException expected){}}
  public static void main(String[] args) throws Exception {
    URL root=new URL("https://github.com/PrinceG16/pulsefall/releases/latest/download/music-pack.zip");
    if(!PackDownloadPolicy.allowed(root))throw new AssertionError("GitHub rejected");
    URL asset=PackDownloadPolicy.redirect(root,"https://release-assets.githubusercontent.com/a?signature=x",1);
    if(!PackDownloadPolicy.allowed(asset))throw new AssertionError("GitHub asset rejected");
    if(PackDownloadPolicy.allowed(new URL("http://github.com/file")))throw new AssertionError("HTTP accepted");
    if(PackDownloadPolicy.allowed(new URL("https://github.com.evil.example/file")))throw new AssertionError("lookalike accepted");
    if(PackDownloadPolicy.allowed(new URL("https://evilgithubusercontent.com/file")))throw new AssertionError("suffix lookalike accepted");
    if(PackDownloadPolicy.allowed(new URL("https://github.com:8443/file")))throw new AssertionError("unexpected port accepted");
    reject(()->PackDownloadPolicy.redirect(root,"http://github.com/file",1));
    reject(()->PackDownloadPolicy.redirect(root,"https://example.org/file",1));
    reject(()->PackDownloadPolicy.redirect(root,"/file",6));
    reject(()->PackDownloadPolicy.redirect(root,null,1));
    PackDownloadPolicy.checkStatus(200);reject(()->PackDownloadPolicy.checkStatus(404));
    PackDownloadPolicy.checkSize(PackDownloadPolicy.MAX_BYTES);reject(()->PackDownloadPolicy.checkSize(PackDownloadPolicy.MAX_BYTES+1));
  }
}'''

class PackDownloadPolicyTest(unittest.TestCase):
    def test_url_redirect_status_and_size_rules(self):
        with tempfile.TemporaryDirectory() as td:
            source=Path(td)/'PackDownloadPolicyHarness.java'
            source.write_text(HARNESS)
            implementation=ROOT/'app/src/main/java/com/example/pulsefall/PackDownloadPolicy.java'
            subprocess.run(['java','-m','jdk.compiler/com.sun.tools.javac.Main','-d',td,str(source),str(implementation)],check=True)
            subprocess.run(['java','-cp',td,'com.example.pulsefall.PackDownloadPolicyHarness'],check=True)

if __name__ == '__main__':
    unittest.main()
