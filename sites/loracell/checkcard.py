# Copyright (c) 2026 Jonathan Yantis. MIT.
"""Check the static HTML served to link preview crawlers without running JavaScript."""
from html.parser import HTMLParser
from pathlib import PurePosixPath
import struct
from urllib.parse import urlsplit


class Preview(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tags={}
        self.in_head=False

    def handle_starttag(self,tag,attrs):
        if tag=='head':
            self.in_head=True
        if not self.in_head:return
        a=dict(attrs)
        if tag=='meta':
            key=a.get('property') or a.get('name') or ''
            if not key.startswith(('og:','twitter:')):return
            value=a.get('content')
        elif tag=='link' and a.get('rel') in ('canonical','icon'):
            key=a['rel']
            value=a.get('href')
            if key=='icon' and value!='assets/favicon.svg':return
        else:
            return
        if key in self.tags or not value or not value.strip():
            raise ValueError(f'Empty or duplicate social metadata {key}')
        self.tags[key]=value

    def handle_endtag(self,tag):
        if tag=='head':self.in_head=False


def verify(public):
    base='https://loracell.net/'
    titles=set()
    for name in ('index.html','compare.html','engineering.html','operators.html','designer.html','compatibility.html'):
        head=Preview()
        head.feed((public/name).read_text())
        fields=head.tags
        url=base+('' if name=='index.html' else name)
        required={'og:site_name':'LoRaCell 2G (TDMA)','canonical':url,'og:url':url,'og:type':'website','twitter:card':'summary_large_image',
                  'og:image:width':'1200','og:image:height':'630','og:image:type':'image/png',
                  'icon':'assets/favicon.svg'}
        for key,expected in required.items():
            if fields.get(key)!=expected:raise ValueError((name,key,fields.get(key),expected))
        for key in ('title','description','image','image:alt'):
            if not fields.get('og:'+key) or fields.get('twitter:'+key)!=fields['og:'+key]:
                raise ValueError((name,'missing or inconsistent preview',key))
        image=fields['og:image']
        parts=urlsplit(image)
        if not image.startswith(base+'assets/') or '..' in PurePosixPath(parts.path).parts or parts.query or parts.fragment:
            raise ValueError((name,'invalid image',image))
        png=(public/parts.path.lstrip('/')).read_bytes()
        if png[:16]!=b'\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR' or struct.unpack('>II',png[16:24])!=(1200,630):
            raise ValueError((name,'unexpected PNG dimensions',image))
        titles.add(fields['og:title'])
    if len(titles)!=6:raise ValueError('Each page needs its own link title')
    for icon in ('loracell.svg','favicon.svg'):
        if b'<svg' not in (public/'assets'/icon).read_bytes():raise ValueError(icon)
