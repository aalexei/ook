'''
Images uploaded by users, e.g. for space backgrounds.

An Image node holds name, mime_type, ext, size, width, height (when known) and the
blake2b hash; the file itself is in the file store (graph.filepath). Images belong to
one user: User -Has-> Image. Spaces refer to them with 'bgimage': <uid>.
'''
import base64
import hashlib
import re
import shutil
import struct
from pathlib import Path
from .exceptions import ResourceNotFoundException, ValidationException
from . import ook

MAX_BYTES = 20 * 1024 * 1024
EXTENSIONS = {'image/png': '.png', 'image/jpeg': '.jpg', 'image/gif': '.gif',
              'image/webp': '.webp', 'image/svg+xml': '.svg'}

#
# Recognising images
#
def sniff_type(data: bytes):
    '''
    MIME type from the content (not the file name), or None if not a supported image
    '''
    if data.startswith(b'\x89PNG\r\n\x1a\n'):
        return 'image/png'
    if data.startswith(b'\xff\xd8\xff'):
        return 'image/jpeg'
    if data[:6] in (b'GIF87a', b'GIF89a'):
        return 'image/gif'
    if data[:4] == b'RIFF' and data[8:12] == b'WEBP':
        return 'image/webp'
    head = data[:2048].lstrip(b'\xef\xbb\xbf').lstrip()
    if head.startswith((b'<?xml', b'<svg', b'<!--', b'<!DOCTYPE svg')) and b'<svg' in data[:4096]:
        return 'image/svg+xml'
    return None

def dimensions(data: bytes, mime_type: str):
    '''
    (width, height) in pixels where it can be read from the header, else (None, None)
    '''
    try:
        if mime_type == 'image/png':
            return struct.unpack('>II', data[16:24])
        if mime_type == 'image/gif':
            return struct.unpack('<HH', data[6:10])
        if mime_type == 'image/webp':
            chunk = data[12:16]
            if chunk == b'VP8X':
                w = int.from_bytes(data[24:27], 'little') + 1
                h = int.from_bytes(data[27:30], 'little') + 1
                return w, h
            if chunk == b'VP8L':
                bits = int.from_bytes(data[21:25], 'little')
                return (bits & 0x3FFF) + 1, ((bits >> 14) & 0x3FFF) + 1
            if chunk == b'VP8 ':
                w, h = struct.unpack('<HH', data[26:30])
                return w & 0x3FFF, h & 0x3FFF
        if mime_type == 'image/jpeg':
            i = 2
            while i + 9 < len(data):
                if data[i] != 0xFF:
                    i += 1
                    continue
                marker = data[i+1]
                length = struct.unpack('>H', data[i+2:i+4])[0]
                # start-of-frame markers hold the size (not DHT/JPG/DAC: C4, C8, CC)
                if 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC):
                    h, w = struct.unpack('>HH', data[i+5:i+9])
                    return w, h
                i += 2 + length
        if mime_type == 'image/svg+xml':
            tag = re.search(rb'<svg\b[^>]*>', data[:8192], re.S)
            if tag:
                attrs = tag.group(0)
                size = lambda name: re.search(rb'\b' + name + rb'\s*=\s*["\']\s*([\d.]+)\s*(px)?\s*["\']', attrs)
                w, h = size(rb'width'), size(rb'height')
                if w and h:
                    return round(float(w.group(1))), round(float(h.group(1)))
                vb = re.search(rb'\bviewBox\s*=\s*["\']\s*[-\d.]+[\s,]+[-\d.]+[\s,]+([\d.]+)[\s,]+([\d.]+)', attrs)
                if vb:
                    return round(float(vb.group(1))), round(float(vb.group(2)))
    except (struct.error, ValueError):
        pass
    return None, None

def _hash(data: bytes):
    # same encoding as ook.hashFile
    return base64.b32encode(hashlib.blake2b(data, digest_size=20).digest()).decode()

#
# A user's images
#
def user_images(user):
    return sorted(user.outN('n.kind = "Image"'), key=lambda i: (i.get('name', '').lower(), i['ctime']))

def owned_image(G, user, uid):
    image = G.getuid(uid)
    if image is None or image['kind'] != 'Image' or user['uid'] not in image.inN('e.kind="Has"'):
        raise ResourceNotFoundException("No such image")
    return image

def add_image(G, user, name, data: bytes):
    '''
    Store an uploaded image for user. Returns (image, created): an identical image the
    user already has is reused rather than stored twice.
    '''
    if len(data) > MAX_BYTES:
        raise ValidationException(f"Images can be at most {MAX_BYTES // (1024*1024)} MB")
    mime_type = sniff_type(data)
    if mime_type is None:
        raise ValidationException("Not a PNG, JPEG, GIF, WebP or SVG image")
    digest = _hash(data)
    for image in user.outN('n.kind = "Image"'):
        if image.get('blake2b') == digest:
            return image, False

    width, height = dimensions(data, mime_type)
    image = G.Node('Image', name=(Path(name).stem or 'image')[:200], mime_type=mime_type,
                   ext=EXTENSIONS[mime_type], size=len(data), width=width, height=height, blake2b=digest)
    target = G.filepath(image)
    target.parent.mkdir(parents=True, exist_ok=True)
    ook.atomicWrite(target, data)
    with G.transaction():
        image.save()
        G.Edge(user, 'Has', image).save()
    return image, True

def rename_image(image, name):
    name = name.strip()
    if not name:
        raise ValidationException("Image name must not be empty")
    image['name'] = name[:200]
    image.save()

def spaces_using(user, image):
    '''
    The user's spaces with this image as background
    '''
    return [s for s in user.outN('n.kind = "Space"') if s.get('bgimage') == image['uid']]

def delete_image(G, user, image):
    '''
    Delete an image: removed as background from the user's spaces, node deleted,
    file moved to TRASH. Returns the number of spaces whose background was cleared.
    '''
    from . import spaces
    cleared = 0
    with G.transaction():
        for space in spaces_using(user, image):
            spaces.set_background(space, image=None)
            cleared += 1
        image.delete(disconnect=True)
    folder = G.filepath(image).parent
    if folder.exists():
        G.trashpath.mkdir(parents=True, exist_ok=True)
        target = G.trashpath/folder.name
        if target.exists():
            target = G.trashpath/f"{folder.name}_{image['blake2b'][:8]}"
        shutil.move(folder, target)
    return cleared
