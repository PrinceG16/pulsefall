"""Device-independent checks for translating AudioTimestamp anchors to input times."""
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
HARNESS = '''package com.example.pulsefall;
public class PresentationClockHarness {
  static void expect(long want,long got) {if(want!=got)throw new AssertionError(want+" != "+got);}
  public static void main(String[] args) {
    long a=10_000_000_000L;
    expect(48_000, PresentationClock.frameAt(48_000,a,a,48_000,200_000,300_000));
    expect(36_000, PresentationClock.frameAt(48_000,a,a-250_000_000L,48_000,200_000,300_000));
    expect(60_000, PresentationClock.frameAt(48_000,a,a+250_000_000L,48_000,200_000,300_000));
    expect(50_000, PresentationClock.frameAt(48_000,a,a+500_000_000L,48_000,50_000,300_000));
    expect(0, PresentationClock.frameAt(48_000,a,a-2_000_000_000L,48_000,200_000,300_000));
    expect(96_000, PresentationClock.frameAt(48_000,a,a+10_000_000_000L,48_000,200_000,96_000));
  }
}'''

class PresentationClockTest(unittest.TestCase):
    def test_timestamp_mapping(self):
        with tempfile.TemporaryDirectory() as td:
            source = Path(td) / 'PresentationClockHarness.java'
            source.write_text(HARNESS)
            implementation = ROOT / 'app/src/main/java/com/example/pulsefall/PresentationClock.java'
            subprocess.run(['java', '-m', 'jdk.compiler/com.sun.tools.javac.Main', '-d', td, str(source), str(implementation)], check=True)
            subprocess.run(['java', '-cp', td, 'com.example.pulsefall.PresentationClockHarness'], check=True)

if __name__ == '__main__':
    unittest.main()
