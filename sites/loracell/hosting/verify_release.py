#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT.
"""Check a locally staged HTTP server against a reviewed LoRaCell public tree."""
import argparse
from http.client import HTTPConnection
from pathlib import Path
from urllib.parse import quote
import gzip
import json
import xml.etree.ElementTree as ET


def verify(public, port):
    conn = HTTPConnection('127.0.0.1', port, timeout=12)
    count = 0

    def request(path, expect=200, method='GET', **headers):
        nonlocal count
        conn.request(method, path, headers=headers)
        r = conn.getresponse()
        data = r.read()
        count += 1
        assert r.status == expect, (path, r.status, expect)
        assert r.getheader('X-Content-Type-Options') == 'nosniff', path
        if r.getheader('Content-Encoding') == 'gzip':
            data = gzip.decompress(data)
        return data, r

    files = [p for p in sorted(public.rglob('*')) if p.is_file()]
    archive = {'loracell-1g-scaling-v1.pdf', 'loracell-1g-scaling-v2.pdf'}
    primary = 'loracell-2g-v1.pdf'
    assert {p.name for p in files if p.suffix == '.pdf'} == archive | {primary}
    for p in files:
        rel = p.relative_to(public)
        assert not p.is_symlink() and all(not x.startswith('.') for x in rel.parts)
        path = '/' + quote(rel.as_posix())
        data, r = request(path, **{'Accept-Encoding':'gzip'})
        assert data == p.read_bytes(), path
        mime = r.getheader('Content-Type').split(';')[0]
        expected = {'.html':'text/html','.svg':'image/svg+xml','.png':'image/png',
                    '.csv':'text/csv','.json':'application/json','.md':'text/markdown',
                    '.pdf':'application/pdf','.webmanifest':'application/manifest+json'}
        if p.suffix in expected:
            assert mime == expected[p.suffix], (path, mime)
        if p.suffix == '.pdf':
            assert r.getheader('Content-Disposition') == 'inline'
            assert ('noindex' in r.getheader('X-Robots-Tag','')) == (p.name in archive)
            partial, q = request(path, 206, Range='bytes=0-511')
            assert partial == data[:512] and q.getheader('Content-Range') == f'bytes 0-511/{len(data)}'
            request(path, 304, **{'If-None-Match':r.getheader('ETag')})

    for stem in ('index','compare','engineering','operators','compatibility','designer'):
        path = '/' if stem == 'index' else '/'+stem+'.html'
        html = (public/(stem+'.html')).read_bytes()
        image = b'https://loracell.net/assets/loracell-2g-tdma.png'
        head, response = request(path, 206, Range='bytes=0-8191')
        assert image in head and b'og:image:alt' in head and head == html[:8192]
        cases = [('', '*/*', 'html'), ('', 'text/html, */*;q=0.1', 'html'),
                 ('', 'text/markdown', 'md'), ('', 'text/markdown, */*;q=0.1','md'),
                 ('', 'application/json', 'json'), ('','text/markdown;q=0','html'),
                 ('', 'application/json;q=0.0','html'), ('?format=html','text/markdown','html'),
                 ('?format=markdown', 'text/html', 'md'), ('?format=json','text/html','json'),
                 ('?network=us&route=shortcut','text/html','html')]
        tags = set()
        for query, accept, ext in cases:
            body, r = request(path+query, Accept=accept)
            assert body == (public/(stem+'.'+ext)).read_bytes(), (path,query,accept)
            assert 'accept' in {h.strip().lower() for h in r.getheader('Vary','').split(',')}
            assert '<https://loracell.net'+path+'>; rel="canonical"' in r.getheader('Link','')
            assert 'describedby' in r.getheader('Link','')
            assert 'noindex' not in r.getheader('X-Robots-Tag','')
            if ext!='html':
                assert 'no-store' in r.getheader('Cache-Control','')
            tags.add(r.getheader('ETag'))
        assert len(tags)==3 and None not in tags
    paper = json.loads((public/'results.json').read_bytes())['paper']
    assert paper['pages'] == 17 and paper['url'] == 'https://loracell.net/' + primary
    assert paper['status'] == '2G first edition'
    for node in ET.parse(public/'sitemap.xml').findall('.//{*}loc'):
        assert node.text.startswith('https://loracell.net/')
        request(node.text[len('https://loracell.net'):])
    for path in ('/missing-page','/loracell-1g-scaling-draft-2.pdf','/invalid.csv'):
        body,r = request(path,404)
        assert 'no-store' in r.getheader('Cache-Control',''),path
    body,r=request('/healthz')
    assert body.strip()==b'ok' and 'no-store' in r.getheader('Cache-Control','')
    conn.close()
    print(f'{len(files)} matching files, {count} HTTP requests passed')


if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('port',type=int)
    parser.add_argument('--public',type=Path,default=Path(__file__).resolve().parents[1]/'public')
    args=parser.parse_args()
    if not __debug__:parser.error('Run with assertions enabled')
    verify(args.public,args.port)
