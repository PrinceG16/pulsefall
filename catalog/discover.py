#!/usr/bin/env python3
"""Try Topic and SoundCloud candidates for the ranked catalog.

Requires yt-dlp and ffmpeg. An iTunes album-track metadata match supplies an
independent duration check; its preview audio is never downloaded. The output
is input for tools/prepare.py, not proof of a playable chart.
"""
import argparse, hashlib, json, re, shutil, subprocess, sys, tempfile, unicodedata
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

BAD = re.compile(r'\b(live|remix|sped up|slowed|karaoke|instrumental|clean|radio edit|music video|shorts|cover|acoustic|demo|remaster(?:ed)?)\b', re.I)

def norm(value):
    value = unicodedata.normalize('NFKD', value).casefold()
    value = ''.join(c for c in value if not unicodedata.combining(c))
    return re.sub(r'[^a-z0-9]+', ' ', value).strip()

def apple_references(artist, title):
    query = urlencode({'term': artist + ' ' + title, 'entity': 'song', 'limit': 50})
    request = Request('https://itunes.apple.com/search?' + query, headers={'User-Agent':'offline-rhythm-catalog/1.0'})
    with urlopen(request, timeout=20) as response: results = json.load(response).get('results', [])
    matches = [r for r in results if norm(r.get('artistName','')) == norm(artist)
               and norm(r.get('trackName','')) == norm(title)
               and r.get('trackTimeMillis', 0) >= 90000 and r.get('collectionName')]
    if not matches: raise ValueError('No exact artist/title album-track reference found on iTunes')
    return matches

def run(cmd, timeout=120):
    try:
        return subprocess.run(cmd, check=True, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout)
    except subprocess.CalledProcessError as exc:
        detail = (exc.stderr or '').strip().splitlines()
        raise ValueError(f'{cmd[0]} failed: {detail[-1] if detail else exc}') from exc

def attempt(entry, output):
    artist, title = entry['artist'], entry['title']
    references = apple_references(artist, title)
    queries = [('youtube', f"ytsearch10:{artist} {title} official audio topic"),
               ('soundcloud', f"scsearch10:{artist} {title}")]
    errors = []
    for service, query in queries:
        try:
            search = json.loads(run(['yt-dlp','--no-warnings','--dump-single-json','--flat-playlist',query], 90).stdout)
        except (ValueError, subprocess.SubprocessError, OSError) as exc:
            errors.append(f'{service} search: {exc}'); continue
        eligible = []
        for candidate in search.get('entries', []):
            channel = candidate.get('channel') or candidate.get('uploader') or ''
            name = candidate.get('title') or ''
            if BAD.search(name) and not BAD.search(title): continue
            if service == 'youtube':
                matched = norm(channel) == norm(artist + ' Topic') and norm(name) == norm(title)
                url = 'https://www.youtube.com/watch?v=' + str(candidate.get('id') or '')
            else:
                # Exact artist-name accounts and a known label upload are only candidates:
                # names can be impersonated and must be reviewed before release.
                matched = (norm(channel) == norm(artist) and norm(name) == norm(title)) or (
                    norm(channel) == 'big beat records' and norm(name) == norm(artist + ' ' + title))
                url = candidate.get('webpage_url') or ''
                matched = matched and url.startswith('https://soundcloud.com/')
            if not matched or not candidate.get('duration'): continue
            reference = min(references, key=lambda r: abs(candidate['duration'] - r['trackTimeMillis']/1000))
            if abs(candidate['duration'] - reference['trackTimeMillis']/1000) <= 1:
                eligible.append((candidate, reference, url))
        if not eligible:
            errors.append(f'{service}: no exact artist/title candidate within one second of an album reference')
        for candidate, reference, url in eligible:
            try:
                with tempfile.TemporaryDirectory() as tmp:
                    template = str(Path(tmp) / 'audio.%(ext)s')
                    run(['yt-dlp','--no-playlist','--no-warnings','-f','bestaudio','-o',template,url], 300)
                    files = list(Path(tmp).glob('audio.*'))
                    if len(files) != 1: raise ValueError('Download did not produce exactly one audio file')
                    audio = files[0]
                    # Measure actual decoded samples, not just the container's declared length.
                    pcm = Path(tmp) / 'decoded.pcm'
                    run(['ffmpeg','-v','error','-xerror','-i',str(audio),'-map','0:a:0',
                         '-ac','1','-ar','8000','-f','s16le',str(pcm)], 300)
                    duration = pcm.stat().st_size / 16000
                    if abs(duration - reference['trackTimeMillis']/1000) > 1:
                        raise ValueError('Decoded sample duration differs from reference by more than one second')
                    target = output / f"{entry['rank']:03d}-{re.sub('[^a-z0-9]+','-',norm(artist + ' ' + title)).strip('-')}{audio.suffix}"
                    shutil.copyfile(audio, target)
                    return {'rank':entry['rank'],'status':'audio_acquired_identity_and_chart_unvalidated','path':target.name,
                            'sha256':hashlib.sha256(target.read_bytes()).hexdigest(),'decoded_duration_seconds':duration,
                            'source':url,'channel':candidate.get('channel') or candidate.get('uploader'),
                            'reference':reference.get('trackViewUrl'),'album':reference.get('collectionName'),
                            'reference_duration_seconds':reference['trackTimeMillis']/1000,
                            'other_reference_durations_seconds':sorted({r['trackTimeMillis']/1000 for r in references}),
                            'earlier_attempts':errors,
                            'warning':'Artist identity, recording version, redistribution rights and matching chart require review.'}
            except (ValueError, KeyError, subprocess.SubprocessError, OSError) as exc:
                errors.append(f'{url}: {exc}')
    raise ValueError('; '.join(errors))

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--catalog',type=Path,default=Path(__file__).with_name('kworb-top100.json'))
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--rank',type=int,action='append',help='Try only this rank; repeat as needed')
    args=parser.parse_args(); args.output.mkdir(parents=True,exist_ok=True)
    entries=json.loads(args.catalog.read_text(encoding='utf-8'))['entries']
    if args.rank: entries=[e for e in entries if e['rank'] in args.rank]
    report=[]
    missing=[x for x in ('yt-dlp','ffmpeg','ffprobe') if not shutil.which(x)]
    for entry in entries:
        try:
            if missing: raise ValueError('Missing required executables: ' + ', '.join(missing))
            result=attempt(entry,args.output)
        except Exception as exc:
            result={'rank':entry['rank'],'artist':entry['artist'],'title':entry['title'],
                    'status':'unresolved','reason':str(exc)}
        report.append(result); print(json.dumps(result,ensure_ascii=False),flush=True)
    (args.output/'discovery-report.json').write_text(json.dumps(report,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
    print('Audio downloads are not playable until a matching chart passes validation.',file=sys.stderr)

if __name__ == '__main__': main()
