#!/usr/bin/env python3
"""Fetch the first 100 rows of Kworb's Spotify cumulative-stream ranking.

The parser deliberately fails closed if the source changes shape; an incomplete
or malformed fetch must never silently replace the last good catalog.
"""
import argparse
from datetime import datetime, timezone
from html.parser import HTMLParser
import hashlib
import json
from pathlib import Path
import re
import tempfile
import urllib.request

SOURCE = 'https://kworb.net/spotify/songs.html'

class RankingParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.in_table = self.in_body = self.in_row = self.in_cell = False
        self.cells, self.rows, self.text = [], [], []
    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == 'table' and 'addpos' in attrs.get('class', '').split():
            if self.in_table:
                raise ValueError('Nested ranking table')
            self.in_table = True
        elif self.in_table and tag == 'tbody': self.in_body = True
        elif self.in_body and tag == 'tr':
            self.in_row, self.cells = True, []
        elif self.in_row and tag == 'td':
            self.in_cell, self.text = True, []
    def handle_data(self, data):
        if self.in_cell: self.text.append(data)
    def handle_endtag(self, tag):
        if tag == 'td' and self.in_cell:
            self.cells.append(''.join(self.text).strip()); self.in_cell = False
        elif tag == 'tr' and self.in_row:
            self.rows.append(self.cells); self.in_row = False
        elif tag == 'tbody' and self.in_body: self.in_body = False
        elif tag == 'table' and self.in_table: self.in_table = False

def parse(data, fetched):
    p = RankingParser(); p.feed(data.decode('utf-8'))
    if len(p.rows) < 100: raise ValueError(f'Expected at least 100 rows, got {len(p.rows)}')
    entries = []
    for rank, cells in enumerate(p.rows[:100], 1):
        if len(cells) < 2 or ' - ' not in cells[0] or not re.fullmatch(r'[\d,]+', cells[1]):
            raise ValueError(f'Unexpected row {rank}: {cells!r}')
        artist, title = cells[0].split(' - ', 1)
        if not artist or not title: raise ValueError(f'Empty artist or title at rank {rank}')
        streams = int(cells[1].replace(',', ''))
        if entries and streams > entries[-1]['streams']:
            raise ValueError(f'Stream totals are not descending at rank {rank}')
        entries.append({'rank': rank, 'artist': artist, 'title': title, 'streams': streams,
                        'status': 'unavailable',
                        'reason': 'Full recording and matching chart have not been acquired and validated.'})
    return {'source': SOURCE, 'retrieved_at': fetched, 'source_sha256': hashlib.sha256(data).hexdigest(), 'entries': entries}

def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--html', type=Path, help='Parse a previously downloaded page instead of fetching')
    ap.add_argument('--output', type=Path, default=Path(__file__).with_name('kworb-top100.json'))
    args = ap.parse_args()
    if args.html: data = args.html.read_bytes()
    else:
        req = urllib.request.Request(SOURCE, headers={'User-Agent': 'Mozilla/5.0 (compatible; offline-rhythm-catalog/1.0)'})
        with urllib.request.urlopen(req, timeout=30) as resp: data = resp.read()
    result = parse(data, datetime.now(timezone.utc).isoformat(timespec='seconds'))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile('w', encoding='utf-8', dir=args.output.parent, delete=False) as f:
        json.dump(result, f, indent=2, ensure_ascii=False); f.write('\n'); tmp = Path(f.name)
    tmp.replace(args.output)
    print(f"Saved {len(result['entries'])} rows to {args.output}; source SHA-256 {result['source_sha256']}")

if __name__ == '__main__': main()
