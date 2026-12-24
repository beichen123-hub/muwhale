"""Bounded Matroska header check for AVC with a stale Dolby Vision Profile 8 mapping."""
import asyncio
from dataclasses import dataclass
import hashlib
import re
import time
import zlib

import aiohttp
from yarl import URL

from .drive import safe_cdn

LIMIT = 128 * 1024
SEGMENT, TRACKS, ENTRY, MAPPING, CRC = 0x18538067, 0x1654AE6B, 0xAE, 0x41E4, 0xBF
RANGE = re.compile(r"bytes (\d+)-(\d+)/(\d+)")
HEADERS = {"Accept-Encoding": "identity"}


def _vint(data, pos, *, tag=False):
    width = 9 - data[pos].bit_length()
    if width > (4 if tag else 8) or pos + width > len(data):
        raise ValueError
    value = int.from_bytes(data[pos:pos + width], "big")
    if not tag:
        mask = (1 << (7 * width)) - 1
        value &= mask
        if value == mask:
            value = None
    return value, pos + width


def _children(data, start, end):
    pos = start
    while pos < end:
        tag, size_at = _vint(data, pos, tag=True)
        size, body = _vint(data, size_at)
        if size is None and tag != SEGMENT:
            raise ValueError
        stop = body + size if size is not None else end
        if tag == SEGMENT:
            stop = min(end, stop)
        if stop > end or body > stop:
            raise ValueError
        yield tag, pos, body, stop
        pos = stop


def _update_crc(data, children, end):
    for tag, start, body, stop in children:
        if tag == CRC:
            if stop - body != 4 or start != children[0][1]:
                raise ValueError
            data[body:stop] = zlib.crc32(data[stop:end]).to_bytes(4, "little")


def _fix_entry(data, start, end):
    children = list(_children(data, start, end))
    codecs = [data[b:e] for t, _, b, e in children if t == 0x86]
    kinds = [int.from_bytes(data[b:e], "big") for t, _, b, e in children if t == 0x83]
    if kinds != [1] or codecs != [b"V_MPEG4/ISO/AVC"]:
        return False
    changed = False
    for tag, pos, body, stop in children:
        if tag != MAPPING:
            continue
        mapping = {t: data[b:e] for t, _, b, e in _children(data, body, stop)}
        config = mapping.get(0x41ED, b"")
        if (mapping.get(0x41E7) not in (b"dvvC", b"dvcC") or len(config) < 4
                or config[0] != 1 or config[2] >> 1 != 8):
            continue
        # Replace the mapping with an EBML Void of identical total length.
        # Reuse the old payload, widening the size field by one byte.
        width = body - pos - 1
        if width > 8:
            raise ValueError
        data[pos:body] = b"\xec" + ((1 << (7 * width)) | (stop - body)).to_bytes(width, "big")
        changed = True
    if changed:
        _update_crc(data, children, end)
    return changed


def header_patch(prefix):
    """Return (offset, replacement) for the Tracks element only, or None."""
    if not prefix.startswith(b"\x1a\x45\xdf\xa3") or len(prefix) > LIMIT:
        return None
    data = bytearray(prefix)
    try:
        for tag, _, body, end in _children(data, 0, len(data)):
            if tag != SEGMENT:
                continue
            for kind, pos, start, stop in _children(data, body, end):
                if kind in (CRC, 0x1F43B675):  # segment CRC or first Cluster
                    return None
                if kind != TRACKS:
                    continue
                tracks = list(_children(data, start, stop))
                changed = False
                for t, _, b, e in tracks:
                    if t == ENTRY:
                        changed |= _fix_entry(data, b, e)
                if changed:
                    _update_crc(data, tracks, stop)
                    return pos, bytes(data[pos:stop])
                return None
    except (IndexError, ValueError, OverflowError):
        return None
    return None


@dataclass(frozen=True)
class Patch:
    offset: int
    tracks: bytes
    length: int
    etag: str

    def apply(self, chunk, position):
        left = max(position, self.offset)
        right = min(position + len(chunk), self.offset + len(self.tracks))
        if left >= right:
            return chunk
        return (chunk[:left - position] + self.tracks[left - self.offset:right - self.offset]
                + chunk[right - position:])


async def inspect_stream(lib, url):
    """Never persist signed URLs. Cache at most 32 short-lived probe results."""
    target = URL(safe_cdn(url), encoded=True)
    key = hashlib.sha256(url.encode()).digest()
    now = time.monotonic()
    expires, patch = lib.mkv_checks.get(key, (0, None))
    if now < expires:
        return patch
    try:
        async with lib.http.get(target, headers={**HEADERS, "Range": f"bytes=0-{LIMIT-1}"},
                                allow_redirects=False, auto_decompress=False,
                                timeout=aiohttp.ClientTimeout(total=6)) as resp:
            match = RANGE.fullmatch(resp.headers.get("Content-Range", ""))
            if (resp.status != 206 or not match or match[1] != "0"
                    or resp.headers.get("Content-Encoding", "identity") != "identity"):
                return None
            length = int(match[3])
            size = int(match[2]) + 1
            if not 0 < size <= min(length, LIMIT):
                return None
            data = await resp.content.readexactly(size)
            result = header_patch(data)
            patch = Patch(*result, length, resp.headers.get("ETag", "")) if result else None
    except (aiohttp.ClientError, asyncio.IncompleteReadError, TimeoutError, ValueError):
        return None
    if len(lib.mkv_checks) >= 32:
        lib.mkv_checks.pop(next(iter(lib.mkv_checks)))
    lib.mkv_checks[key] = (now + 60, patch)
    return patch
