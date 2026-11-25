"""Allow-list HTML cleaner for the in-system system file.

Only document tags survive (headings, paragraphs, lists, tables, boxes, code). Every attribute
except a short list is dropped, so no script, event handler, style or javascript: link can be
saved - even by a super admin pasting from somewhere else."""
from html import escape
from html.parser import HTMLParser
import re

ALLOWED = {
    'h1', 'h2', 'h3', 'h4', 'p', 'br', 'hr', 'strong', 'b', 'em', 'i', 'u', 's', 'sub', 'sup',
    'ul', 'ol', 'li', 'table', 'thead', 'tbody', 'tr', 'th', 'td', 'blockquote', 'pre', 'code',
    'div', 'span', 'a', 'mark',
}
VOID = {'br', 'hr'}
DROP_WITH_CONTENT = {'script', 'style', 'iframe', 'object', 'embed', 'template', 'noscript', 'svg', 'math',
                     'head', 'title', 'textarea', 'select', 'button'}
ATTRS = {
    'a': {'href'},
    'td': {'colspan', 'rowspan', 'class'},
    'th': {'colspan', 'rowspan', 'class'},
    'div': {'class'},
    'p': {'class'},
    'span': {'class'},
    'table': {'class'},
}
# the classes the editor and the bundled edition use - anything else is dropped
CLASSES = {'sf-box', 'sf-box-info', 'sf-box-ok', 'sf-box-warn', 'sf-box-bad', 'sf-box-purple',
           'sf-c', 'sf-key', 'sf-cover', 'sf-cover-title', 'sf-cover-sub'}
SAFE_HREF = re.compile(r'^(https?://|#|/(?![/\\]))', re.I)
TAG_MAP = {'b': 'strong', 'i': 'em'}


class _Cleaner(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out = []
        self.stack = []
        self.skip = 0

    def handle_starttag(self, tag, attrs):
        tag = tag.lower()
        if tag in DROP_WITH_CONTENT:
            self.skip += 1
            return
        if self.skip:
            return
        tag = TAG_MAP.get(tag, tag)
        if tag not in ALLOWED:
            return
        keep = []
        for name, value in attrs:
            name = (name or '').lower()
            value = value or ''
            if name not in ATTRS.get(tag, ()):
                continue
            if name == 'href':
                value = value.strip()
                if not SAFE_HREF.match(value):
                    continue
            elif name in ('colspan', 'rowspan'):
                if not (value.isascii() and value.isdigit()) or len(value) > 2 or not 1 <= int(value) <= 50:
                    continue
            elif name == 'class':
                value = ' '.join(c for c in value.split() if c in CLASSES)
                if not value:
                    continue
            keep.append(f' {name}="{escape(value, quote=True)}"')
        if tag == 'a':
            keep.append(' rel="noopener noreferrer"')
        self.out.append(f'<{tag}{"".join(keep)}>')
        if tag not in VOID:
            self.stack.append(tag)

    def handle_startendtag(self, tag, attrs):
        if tag.lower() in DROP_WITH_CONTENT and tag.lower() not in ('script', 'style', 'textarea', 'title', 'iframe', 'noscript'):
            return                             # <svg/>, <object/>: nothing inside to drop
        self.handle_starttag(tag, attrs)
        tag = TAG_MAP.get(tag.lower(), tag.lower())
        if tag not in VOID and self.stack and self.stack[-1] == tag:
            self.handle_endtag(tag)

    def handle_endtag(self, tag):
        tag = tag.lower()
        if self.skip:
            if tag in DROP_WITH_CONTENT:
                self.skip -= 1
            return
        tag = TAG_MAP.get(tag, tag)
        if tag not in ALLOWED or tag in VOID or tag not in self.stack:
            return
        while self.stack:                      # close anything left open inside it
            top = self.stack.pop()
            self.out.append(f'</{top}>')
            if top == tag:
                break

    def handle_data(self, data):
        if not self.skip:
            self.out.append(escape(data, quote=False))

    def result(self):
        while self.stack:
            self.out.append(f'</{self.stack.pop()}>')
        return ''.join(self.out)


def clean_html(html):
    c = _Cleaner()
    c.feed(html or '')
    c.close()
    return c.result()
