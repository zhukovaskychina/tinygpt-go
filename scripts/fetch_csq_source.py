"""Fetch pinned CSQ bytes with verified HTTP ranges and Git blob identities."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import urllib.request

COMMIT = '9c1f1cef296d78a218d196e7bed7706aea1233f1'
FILES = {
    'CSQ_V1.5.json': (11072081, '0c3600ff7ff3b00e5681b9467ed56b7d382f58eb'),
    'README.md': (8339, '7fb2dc9142b5da017d2671106d7ce955f30e4559'),
    'LICENSE': (11357, '261eeb9e9f8b2b4b0d119366dda99c6fd7d35c64'),
    'skills_framework.csv': (5907, '1e619201df30a3187b8f8b23345b6b941714faac'),
}


def fetch(name, size):
    url = f'https://api.github.com/repos/D-Lee419/CSQ/contents/{name}?ref={COMMIT}'
    def part(start):
        end = min(start+262143, size-1)
        request = urllib.request.Request(url, headers={
            'Accept':'application/vnd.github.raw+json',
            'User-Agent':'tinygpt-course-preparation', 'Range':f'bytes={start}-{end}'})
        with urllib.request.urlopen(request, timeout=25) as response:
            if response.status != 206 or response.headers.get('Content-Range') != f'bytes {start}-{end}/{size}':
                raise ValueError('server did not honor exact range')
            body = response.read()
        if len(body) != end-start+1: raise ValueError('partial response length mismatch')
        print(f'download={name} range={start}-{end} bytes={len(body)}', flush=True)
        return body
    with ThreadPoolExecutor(max_workers=4) as executor:
        return url, b''.join(executor.map(part, range(0,size,262144)))


def main():
    root=Path('data/course-expansion-sources-v1/csq');root.mkdir(parents=True, exist_ok=True)
    records=[]
    for name,(size,expected) in FILES.items():
        path=root/name
        if path.exists():
            body=path.read_bytes();url=f'https://api.github.com/repos/D-Lee419/CSQ/contents/{name}?ref={COMMIT}'
        else:
            url,body=fetch(name,size)
        blob=hashlib.sha1(b'blob '+str(len(body)).encode()+b'\0'+body).hexdigest()
        if blob != expected or len(body) != size: raise ValueError((name,blob,expected))
        if not path.exists():
            with path.open('xb') as output: output.write(body)
        records.append(dict(file=name,url=url,git_blob=blob,bytes=len(body),sha256=hashlib.sha256(body).hexdigest()))
    manifest=root/'source-manifest.json'
    if manifest.exists(): raise FileExistsError(manifest)
    manifest.write_text(json.dumps(dict(repository='D-Lee419/CSQ',commit=COMMIT,
        license='Apache-2.0 repository license; see exact LICENSE',files=records),ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print('verified source snapshot',flush=True)


if __name__=='__main__': main()
