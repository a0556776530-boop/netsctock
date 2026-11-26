"""Which files may be attached in the chat, checked by their content and not only by their name.

Allowed: pictures (PNG, JPEG, GIF, WEBP), PDF, Word / Excel / PowerPoint (2007 and later, without
macros), and plain text / CSV. Everything else - programs, scripts, archives, SVG, HTML, files with
macros - is refused. The type the file is served with is decided here, never taken from the browser.
"""
import io
import os
import zipfile

MAX_BYTES = 15 * 1024 * 1024
THUMB_MAX = 300 * 1024

_OFFICE = {
    '.docx': ('word',  'application/vnd.openxmlformats-officedocument.wordprocessingml.document', 'word/'),
    '.xlsx': ('excel', 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet', 'xl/'),
    '.pptx': ('ppt',   'application/vnd.openxmlformats-officedocument.presentationml.presentation', 'ppt/'),
}
_TEXT = {'.txt': 'text/plain', '.csv': 'text/csv'}
_MAX_UNZIPPED = 120 * 1024 * 1024     # all parts of one Office file together, unpacked
_MAX_PART = 60 * 1024 * 1024          # one part, unpacked
_MAX_RATIO = 200                      # unpacked / packed, per part
_ACTIVE = ('/embeddings/', '/activex/', 'oleobject', 'vbaproject', 'vbadata', '.exe', '.dll', '.js', '.vbs', '.bat',
           '.cmd', '.ps1', '.hta', '.scr', '.jar', '.msi')

ALLOWED_EXT = ('.png', '.jpg', '.jpeg', '.gif', '.webp', '.pdf') + tuple(_OFFICE) + tuple(_TEXT)


def clean_name(raw):
    name = os.path.basename((raw or '').replace('\\', '/')).strip()
    name = ''.join(c for c in name if c.isprintable() and c not in '<>:"/\\|?*')
    if len(name) > 180:
        base, ext = os.path.splitext(name)
        name = base[:170] + ext[:10]
    return name


def image_kind(data):
    """mime of a picture from its first bytes, or None."""
    if data[:8] == b'\x89PNG\r\n\x1a\n':
        return 'image/png'
    if data[:3] == b'\xff\xd8\xff':
        return 'image/jpeg'
    if data[:6] in (b'GIF87a', b'GIF89a'):
        return 'image/gif'
    if data[:4] == b'RIFF' and data[8:12] == b'WEBP':
        return 'image/webp'
    return None


def _read_part(z, info, limit=2 * 1024 * 1024):
    """One small part of the file, read with a hard size limit."""
    with z.open(info) as f:
        out = f.read(limit + 1)
    if len(out) > limit:
        raise ValueError('part too big')
    return out


_HYPERLINKS = ('http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink',
               'http://purl.oclc.org/ooxml/officeDocument/relationships/hyperlink')
_BAD_REL = ('oleobject', 'package', 'control', 'activex', 'vbaproject', 'attachedtemplate', 'subdocument', 'frame',
            'externallink', 'ddelink', 'oledata')
_BAD_CT = ('macroenabled', 'vbaproject', 'vba', 'oleobject', 'activex', 'officedocument.package', 'ms-office.package')
_BAD_EL = ('ddelink', 'oleobject', 'oleobj', 'control', 'olelink', 'webextension')


def _xml(z, info, limit=2 * 1024 * 1024):
    """Parse one XML part safely. Office never uses DTDs, so a part with one is refused outright
    (this also rules out entity tricks); the parser reads UTF-8 and UTF-16 alike."""
    import xml.etree.ElementTree as ET
    raw = _read_part(z, info, limit)
    probe = raw.decode('utf-16', 'ignore') if raw[:2] in (b'\xff\xfe', b'\xfe\xff') else raw.decode('utf-8', 'ignore')
    if '<!doctype' in probe.lower() or '<!entity' in probe.lower():
        raise ValueError('dtd')
    return ET.fromstring(raw)


def _local(tag):
    return tag.rsplit('}', 1)[-1].lower() if isinstance(tag, str) else ''


def _office_ok(data, folder):
    """A Word / Excel / PowerPoint file is accepted only when it is a plain document: no macros, no
    embedded objects or programs, no ActiveX, no DDE, no templates or parts loaded from another
    address, and it cannot unpack into something huge (a "zip bomb"). The package's own index files
    are read with a real XML parser, so different spellings of the same thing are all caught."""
    import re
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            infos = z.infolist()
            if len(infos) > 3000:
                return False
            names = [i.filename for i in infos]
            if '[Content_Types].xml' not in names or not any(n.startswith(folder) for n in names):
                return False
            total = 0
            for i in infos:
                if i.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED) or i.flag_bits & 0x1:
                    return False                      # odd packing or a password
                if i.file_size > _MAX_PART or (i.compress_size and i.file_size / i.compress_size > _MAX_RATIO and i.file_size > 1024 * 1024):
                    return False
                total += i.file_size
                low = i.filename.lower().replace('\\', '/')
                parts = low.split('/')
                if low.startswith('/') or '..' in parts or any(p in ('embeddings', 'activex') for p in parts) \
                        or any(a in low for a in _ACTIVE):
                    return False
            if total > _MAX_UNZIPPED:
                return False
            # the list of part types
            for el in _xml(z, z.getinfo('[Content_Types].xml')).iter():
                ct = (el.get('ContentType') or '').lower()
                if any(b in ct for b in _BAD_CT):
                    return False
            for i in infos:
                low = i.filename.lower()
                if low.endswith('.rels'):
                    for el in _xml(z, i).iter():
                        if _local(el.tag) != 'relationship':
                            continue
                        typ = (el.get('Type') or '').strip()
                        mode = (el.get('TargetMode') or '').strip().lower()
                        target = (el.get('Target') or '').strip().lower()
                        kind = typ.rsplit('/', 1)[-1].lower()
                        if kind in _BAD_REL:
                            return False
                        if (mode == 'external' or target.startswith(('\\\\', 'file:', 'http:', 'https:', '//')))\
                                and typ not in _HYPERLINKS:
                            return False
                elif low.endswith('.xml') and i.file_size <= 30 * 1024 * 1024 and (
                        low.startswith('word/') or low.startswith('xl/') or low.startswith('ppt/')):
                    root = _xml(z, i, 30 * 1024 * 1024)
                    for el in root.iter():
                        tag = _local(el.tag)
                        if tag in _BAD_EL:
                            return False
                        if tag in ('instrtext', 'fldsimple'):     # Word field codes: no DDE
                            code = (el.text or '') + ' ' + ' '.join(v for k, v in el.attrib.items() if k.endswith('instr'))
                            if re.search(r'\bDDE(AUTO)?\b', code, re.I):
                                return False
    except Exception:
        return False
    return True


def _text_ok(data):
    if b'\x00' in data:
        return False
    for enc in ('utf-8-sig', 'cp1255'):
        try:
            data.decode(enc)
            return True
        except UnicodeDecodeError:
            pass
    return False


def check_file(name, data):
    """(kind, mime, None) when the file may be attached, (None, None, reason) when not.
    reason: 'size' | 'empty' | 'type'."""
    if not data:
        return None, None, 'empty'
    if len(data) > MAX_BYTES:
        return None, None, 'size'
    ext = os.path.splitext(name.lower())[1]
    if ext in ('.png', '.jpg', '.jpeg', '.gif', '.webp'):
        mime = image_kind(data)
        return ('image', mime, None) if mime else (None, None, 'type')
    if ext == '.pdf':
        return ('pdf', 'application/pdf', None) if data[:5] == b'%PDF-' else (None, None, 'type')
    if ext in _OFFICE:
        kind, mime, folder = _OFFICE[ext]
        return (kind, mime, None) if data[:4] == b'PK\x03\x04' and _office_ok(data, folder) else (None, None, 'type')
    if ext in _TEXT:
        return ('text', _TEXT[ext], None) if _text_ok(data) else (None, None, 'type')
    return None, None, 'type'


def check_thumb(data):
    """A small preview made by the browser: must be a real jpeg/png/webp picture."""
    if not data or len(data) > THUMB_MAX:
        return None
    mime = image_kind(data)
    return mime if mime in ('image/jpeg', 'image/png', 'image/webp') else None


def check_data_uri_photo(uri, max_bytes=400 * 1024):
    """A group / profile picture sent as data:image/...;base64. Returns the uri or None."""
    import base64
    if not uri or not isinstance(uri, str):
        return None
    for prefix in ('data:image/jpeg;base64,', 'data:image/png;base64,', 'data:image/webp;base64,'):
        if uri.startswith(prefix):
            try:
                raw = base64.b64decode(uri[len(prefix):], validate=True)
            except Exception:
                return None
            if len(raw) > max_bytes or image_kind(raw) not in ('image/jpeg', 'image/png', 'image/webp'):
                return None
            return uri
    return None
