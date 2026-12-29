# SPDX-License-Identifier: GPL-3.0-or-later
"""Verified APFS ZIP deltas for reviewed Vibe 39 HDArt. No signing or installation."""
from __future__ import annotations

import copy
import hashlib
import json
import os
from pathlib import Path
import plistlib
import re
import stat
import struct
import zipfile
import zlib

ART = Path("Contents/Resources/HDArt")
SEAL = Path("Contents/_CodeSignature/CodeResources")
PRIMARY = "structures.png"
DAMAGE = "structures-damage.png"
HEADS = "fixed-heads.png"
SPINDLES = "spindles.png"
LAYERS = (PRIMARY, DAMAGE, HEADS, SPINDLES)
CONFIGS = tuple(frozenset(LAYERS[:size]) for size in range(1, len(LAYERS)+1))
DAMAGE_HEADER = struct.pack(">IIBBBBB", 2560, 2048, 8, 6, 0, 0, 0)
HEADS_HEADER = struct.pack(">IIBBBBB", 1536, 2560, 8, 6, 0, 0, 0)
SPINDLES_HEADER = struct.pack(">IIBBBBB", 2048, 2304, 8, 6, 0, 0, 0)
ADDITIONS = {DAMAGE: DAMAGE_HEADER, HEADS: HEADS_HEADER, SPINDLES: SPINDLES_HEADER}
MiB = 1024 ** 2
MAX_FILE = 64 * MiB
MAX_GROUP = 48 * MiB
MAX_ART = 96 * MiB
MAX_REWRITE = 160 * MiB
PNG = b"\x89PNG\r\n\x1a\n"
BUILD39 = "e2a5a3fb6ca28c791dec09555e9a781cdd385a6a4cd5b2f3ce22fc4076801274"
BUILD39_FILES = 890


def require(ok, message):
    if not ok:
        raise ValueError(message)


def reviewed_paths(art):
    """Allow the replacement and individually pinned additions in dependency order."""
    require(isinstance(art, dict) and set(art) in CONFIGS and
            all(isinstance(value, str) and re.fullmatch(r"[a-f0-9]{64}", value)
                for value in art.values()), "Expected the reviewed structures sheet and its optional damage, turret and spindle sheets in sequence")
    return frozenset(ART/name for name in art)


def read_approval(path):
    require(path.resolve(strict=True) == path.absolute() and path.is_file() and path.stat().st_size <= 1024,
            "Expected a small, local artwork approval file")
    def unique(pairs):
        values = dict(pairs)
        require(len(values) == len(pairs), "Duplicate artwork approval")
        return values
    art = json.loads(_small(path, 1024).decode("utf-8"), object_pairs_hook=unique)
    reviewed_paths(art)
    return art


def build_inputs(folder, mode):
    """A preview discovers working sheets. A release selects only approved source files."""
    require(mode in ("preview", "approved"), "Unknown artwork mode")
    source = folder/"build"
    pin = read_approval(folder/"approved.json") if mode == "approved" else None
    chosen = set(pin) if pin is not None else {n for n in LAYERS if
            (source/n).exists() or (source/n).is_symlink()}
    require(chosen in CONFIGS, "Unexpected artwork selection")
    result = {}
    for name in LAYERS:
        if name not in chosen:
            continue
        path = source/name
        require(path.resolve(strict=True) == path.absolute() and path.is_file(), "Unexpected art source")
        data = _small(path)
        digest = hashlib.sha256(data).hexdigest()
        require(pin is None or digest == pin[name], f"{name} differs from approved digest")
        if name in ADDITIONS:
            _png(data, ADDITIONS[name])
        result[name] = (path, digest)
    return result


def _tree(app):
    require(app.is_dir() and app.resolve(strict=True) == app.absolute(), "Nonlocal app or symlink")
    files = set()
    for p in app.rglob("*"):
        mode = p.lstat().st_mode
        require(not p.name.startswith(".") and (stat.S_ISREG(mode) or stat.S_ISDIR(mode)),
                "Unexpected hidden file, symlink or special file")
        if stat.S_ISREG(mode):
            files.add(p.relative_to(app))
    return files


def _small(path, limit=MAX_FILE):
    size = path.stat().st_size
    require(size <= limit, "Member too large for a local delta")
    with path.open("rb") as f:
        data = f.read(size + 1)
    require(len(data) == size, "Member changed length during packaging")
    return data


def _seal(path):
    raw = _small(path, 2 * MiB)
    value = plistlib.loads(raw)
    canonical = plistlib.dumps(value)
    # Apple's codesign writes integral <real> weights without '.0'.
    require(raw in (canonical, re.sub(rb"(<real>[0-9]+)\.0</real>", rb"\1</real>", canonical)),
            "Unexpected resource seal XML, duplicate key, comment or metadata")
    return value


def _png(data, old_header=None):
    """Only non-interlaced 8-bit RGB(A) and pixel chunks. No metadata or second stream."""
    require(data.startswith(PNG), "Invalid PNG signature")
    pos = len(PNG)
    stream = zlib.decompressobj()
    row = length = total = 0
    while pos + 12 <= len(data):
        size, kind = struct.unpack_from(">I4s", data, pos)
        end = pos + 8 + size
        require(end + 4 <= len(data), "Truncated PNG")
        block = memoryview(data)[pos + 8:end]
        require(zlib.crc32(block, zlib.crc32(kind)) == struct.unpack_from(">I", data, end)[0],
                "PNG chunk checksum mismatch")
        if pos == len(PNG):
            require(kind == b"IHDR" and size == 13, "Invalid PNG header")
            w, h, depth, color, comp, filt, interlace = struct.unpack(">IIBBBBB", block)
            require(0 < w <= 8192 and 0 < h <= 8192 and w * h <= 24 * 1024 ** 2 and
                    (depth, color) in {(8, 2), (8, 6)} and comp == filt == interlace == 0,
                    "Unsupported PNG shape or encoding")
            require(block == old_header if old_header is not None else color == 6,
                    "Unexpected atlas dimensions or channels")
            row = 1 + w * (4 if color == 6 else 3)
            length = row * h
        elif kind == b"IDAT":
            require(size and not stream.eof, "Empty or extra PNG stream")
            # Bound inflation even for malformed high-ratio PNGs.
            for start in range(0, size, 65536):
                packet = block[start:start + 65536]
                while packet:
                    out = stream.decompress(packet, MiB)
                    require(not stream.unused_data and total + len(out) <= length,
                            "Unexpected trailing PNG data")
                    require(all(x <= 4 for x in out[(-total) % row::row]), "Invalid PNG row filter")
                    total += len(out)
                    packet = stream.unconsumed_tail
        elif kind == b"IEND":
            require(size == 0 and end + 4 == len(data) and stream.eof and total == length,
                    "Truncated PNG or trailing bytes")
            return
        else:
            raise ValueError("PNG includes metadata or an unapproved chunk")
        pos = end + 4
    raise ValueError("Missing PNG terminator")


def verify_delta(donor_app, candidate_app, art):
    """Check the signed manifest delta against externally reviewed PNG SHA-256 values.

    Call for both editions, alongside the normal deep signature and privacy checks.
    Returns the exact approved relative paths as a frozenset.
    """
    old, new = Path(donor_app), Path(candidate_app)
    before, after = _tree(old), _tree(new)
    allowed = reviewed_paths(art)
    require(ART/PRIMARY in before and all(ART/name not in before for name in ADDITIONS),
            "Unexpected donor artwork inventory")
    require(before | allowed == after, "Unexpected inventory change")
    require(sum((new/p).stat().st_size for p in allowed) <= MAX_ART, "Artwork delta too large")
    expected = _seal(old/SEAL)
    for rel in sorted(allowed):
        require(not (new/rel).stat().st_mode & 0o111, "Unexpected executable artwork")
        raw = _small(new/rel)
        sha = hashlib.sha256(raw).digest()
        require(sha.hex() == art[rel.name], "Artwork differs from approved digest")
        key = str(rel.relative_to("Contents"))
        if rel in before:
            with (old/rel).open("rb") as f:
                original = f.read(29)
            require(original.startswith(PNG) and len(original) == 29, "Missing original PNG header")
            previous = original[16:29]
            require(expected["files2"][key]["hash2"] != sha and isinstance(expected["files"][key], bytes),
                    "Expected an actual change to a sealed PNG")
        else:
            previous = ADDITIONS[rel.name]
            require(key not in expected["files2"] and key not in expected["files"],
                    "New artwork already in original seal")
        _png(raw, previous)
        expected["files"][key] = hashlib.sha1(raw).digest()
        expected["files2"][key] = {"hash2": sha}
    require(_seal(new/SEAL) == expected, "Unexpected change in CodeResources")
    return allowed


def _merged(changes):
    out = []
    for lo, hi in sorted(changes):
        require(0 <= lo < hi, "Invalid archive extent")
        if out and lo <= out[-1][1]:
            out[-1] = (out[-1][0], max(out[-1][1], hi))
        else:
            out.append((lo, hi))
    return out


def _windows(entries, index, directory, available):
    """Candidate windows in the same PNG directory, smallest change first."""
    def room(i):
        return (entries[i+1].header_offset if i+1 < len(entries) else directory) - entries[i].header_offset

    spans = []
    left = index
    while left in available and left >= index - 15:
        size = sum(room(i) for i in range(left, index))
        for right in range(index, min(left + 16, len(entries))):
            if right not in available:
                break
            size += room(right)
            if size > MAX_GROUP:
                break
            spans.append((size, left, right))
        left -= 1
    return sorted(spans)


def _fit(entry, raw, room, fit):
    anchor = copy.copy(entry)
    anchor.extra = b""  # regenerate ZIP64 offset fields in the central directory
    anchor.file_size = len(raw)
    anchor.CRC = zlib.crc32(raw)
    budget = room - len(anchor.FileHeader())
    if budget <= 0:
        return None
    try:
        payload = fit(raw, budget)
    except ValueError:
        return None
    anchor.compress_size = len(payload)
    require(len(payload) == budget and len(anchor.FileHeader()) + len(payload) == room,
            "Invalid exact-length DEFLATE fit")
    check = zlib.decompressobj(-15)
    require(check.decompress(payload, len(raw)+1) == raw and check.eof and
            not check.unused_data and not check.unconsumed_tail, "Invalid raw DEFLATE stream")
    return anchor, payload


def _choose(z, entries, i, windows, data, fit):
    """Keep the replacement in place whenever possible, including modest growth."""
    entry = entries[i]
    raw = data[entry.filename]
    minimum = 0
    for size, left, right in windows:
        if size < minimum:
            continue
        result = _fit(entry, raw, size, fit)
        if result:
            return i, left, right, size, result
        if not minimum:
            # Don't repeatedly recompress a large sheet for every impossible slot.
            minimum = min(len(zlib.compress(raw, level, wbits=-15)) for level in (1, 6, 9))
    # Even a single new image larger than the entire band of contiguous PNGs
    # can be appended once. Give its old extent to an adjacent image using
    # legal empty DEFLATE blocks, with exact consumption checked by _fit.
    for size, left, right in windows:
        if right != left + 1:
            continue
        j = right if i == left else left
        neighbour = entries[j]
        raw = data[neighbour.filename] if neighbour.filename in data else z.read(neighbour)
        result = _fit(neighbour, raw, size, fit)
        if result:
            return j, left, right, size, result
    raise ValueError("No bounded, adjacent PNG space for " + entry.filename)


def rewrite_art(z, data, prefix, fit, date):
    """Fill each old PNG window, appending displaced PNGs once at the original directory.

    This runs only on a disposable clone in ZIP append mode. Other local records
    retain their offsets, including both multi-gigabyte MOF members.
    """
    original = list(z.infolist())
    require(len(original) == len(z.NameToInfo), "Duplicate ZIP entries")
    directory = z.start_dir
    available = {i for i, e in enumerate(original)
                 if e.filename.startswith(prefix) and e.filename.endswith(".png") and
                 "/" not in e.filename[len(prefix):] and e.compress_type == zipfile.ZIP_DEFLATED
                 and e.file_size <= MAX_FILE and e.compress_size <= MAX_GROUP}
    todo = {i for i in available if original[i].filename in data}
    added = sorted(set(data)-set(z.NameToInfo))
    require(prefix+PRIMARY in z.NameToInfo and all(prefix+n not in z.NameToInfo for n in LAYERS[1:]) and
            any(set(data)=={prefix+n for n in group} for group in CONFIGS) and
            len(todo) == 1 and set(added) == set(data)-{prefix+PRIMARY}, "Unexpected ZIP artwork")
    for name in added:
        _png(data[name], ADDITIONS[name[len(prefix):]])

    changes, tail, filled = [], [], {}
    while todo:
        i = max(todo, key=lambda j: len(data[original[j].filename]))
        windows = _windows(original, i, directory, available)
        kept, left, right, size, result = _choose(z, original, i, windows, data, fit)
        anchor, payload = result
        anchor.header_offset = pos = original[left].header_offset
        # Read any displaced neighbour before reusing its physical slot.
        window = set(range(left, right+1))
        for j in sorted(window - {kept}):
            other = copy.copy(original[j])
            other.extra = b""
            body = data[other.filename] if other.filename in data else z.read(original[j])
            tail.append((other, body))
        require(sum(len(body) for _, body in tail) <= MAX_ART, "Relocated PNGs exceed memory budget")
        z.fp.seek(pos)
        z.fp.write(anchor.FileHeader())
        z.fp.write(payload)
        require(z.fp.tell() == pos + size, "PNG slot write overrun")
        changes.append((pos, pos + size))
        filled[left] = anchor
        for j in range(left+1, right+1):
            filled[j] = None
        available -= window
        todo -= window
    keep = [filled.get(i, e) for i, e in enumerate(original) if filled.get(i, e) is not None]
    z.filelist[:] = keep
    z.NameToInfo = {e.filename: e for e in keep}
    for name in added:
        info = zipfile.ZipInfo(name, date)
        info.create_system = 3
        info.external_attr = (stat.S_IFREG | 0o644) << 16
        tail.append((info, data[name]))
    for info, body in tail:
        require(info.filename not in z.NameToInfo, "Duplicate relocated PNG")
        z.writestr(info, body, compress_type=zipfile.ZIP_DEFLATED, compresslevel=1)
    require(set(z.NameToInfo) == {e.filename for e in original} | set(added),
            "Missing ZIP member after relocation")
    z._didModify = True
    return changes, directory


def _outside(donor, result, ranges):
    """Byte-for-byte equality outside the announced writes, with bounded reads."""
    with donor.open("rb") as a, result.open("rb") as b:
        pos = 0
        for lo, hi in ranges:
            require(pos <= lo < hi, "Overlapping range")
            a.seek(pos)
            b.seek(pos)
            while pos < lo:
                size = min(2 * MiB, lo - pos)
                expected = a.read(size)
                require(len(expected) == size and b.read(size) == expected, "Unreported ZIP change")
                pos += size
            pos = hi
        require(pos == result.stat().st_size, "Incomplete kit patch")


def _stream(z, info, digest):
    """ZipFile.read permits trailing bytes within a DEFLATE slot. Reject them."""
    z.fp.seek(info.header_offset)
    hdr = z.fp.read(30)
    n, m = struct.unpack_from("<HH", hdr, 26)
    local = copy.copy(info)
    local.extra = b""
    complete = hdr + z.fp.read(n+m)
    expected = local.FileHeader(zip64=bool(m))
    # An offset-only ZIP64 central record can still have a 2.0 local header.
    require(hdr[:4] == expected[:4] and int.from_bytes(hdr[4:6],"little") in (20,45)
            and complete[6:] == expected[6:], "Unexpected local ZIP metadata")
    stream = zlib.decompressobj(-15)
    h, crc, size, left = hashlib.sha256(), 0, 0, info.compress_size
    while left:
        packet = z.fp.read(min(256 * 1024, left))
        require(packet, "Short raw ZIP payload")
        left -= len(packet)
        while packet:
            data = stream.decompress(packet, MiB)
            require(not stream.unused_data, "Trailing DEFLATE bytes")
            h.update(data)
            crc = zlib.crc32(data, crc)
            size += len(data)
            require(size <= info.file_size, "ZIP payload expands past declared size")
            packet = stream.unconsumed_tail
    require(stream.eof and size == info.file_size and crc == info.CRC and h.hexdigest() == digest,
            "Raw DEFLATE checksum, length or digest mismatch")


def _directory(z):
    """Only canonical ZIP64 sizes/offsets and an exact directory terminator."""
    size = 0
    for e in z.infolist():
        extra = b""
        if max(e.file_size, e.compress_size) > zipfile.ZIP64_LIMIT:
            extra = struct.pack("<QQ", e.file_size, e.compress_size)
        if e.header_offset > zipfile.ZIP64_LIMIT:
            extra += struct.pack("<Q", e.header_offset)
        if extra:
            extra = struct.pack("<HH", 1, len(extra)) + extra
        require(e.extra == extra and e.reserved == e.volume == 0 and
                e.create_version in (20,45) and e.extract_version in (20,45),
                "Unexpected central ZIP metadata")
        size += 46 + len(e.filename.encode("ascii")) + len(extra)
    count, pos = len(z.infolist()), z.start_dir
    end = b""
    if max(size, pos) > zipfile.ZIP64_LIMIT or count > zipfile.ZIP_FILECOUNT_LIMIT:
        end = struct.pack("<4sQHHIIQQQQ", b"PK\x06\x06", 44, 45, 45, 0, 0,
                          count, count, size, pos)
        end += struct.pack("<4sIQI", b"PK\x06\x07", 0, pos+size, 1)
    end += struct.pack("<4sHHHHIIH", b"PK\x05\x06", 0, 0, min(count,65535), min(count,65535),
                       min(size,0xffffffff), min(pos,0xffffffff), 0)
    z.fp.seek(pos + size)
    require(not z.comment and z.fp.read(len(end)+1) == end, "Unexpected ZIP terminator or trailer")


def verify_archive(base, donor, path, app, files, ranges, art):
    """Check local records, reported extents, native modes and every member."""
    core = base.core
    names = {core.APP + "/" + str(p) for p in files}
    core.check_headers(path, names)
    _outside(donor, path, ranges)
    with zipfile.ZipFile(donor) as previous, zipfile.ZipFile(path) as z:
        base.layout.check_layout(z)
        _directory(z)
        require(ranges[-1][0] <= previous.start_dir <= z.start_dir, "Unreported central directory")
        for rel in sorted(files):
            file = app/rel
            info = z.getinfo(core.APP + "/" + str(rel))
            require(info.compress_type == zipfile.ZIP_DEFLATED and info.flag_bits == 0 and
                    info.create_system == 3 and not info.internal_attr and
                    info.external_attr == (stat.S_IFREG | (0o755 if file.stat().st_mode & 0o111 else 0o644)) << 16
                    and (info.external_attr >> 16) & 0o111 == file.stat().st_mode & 0o111 and
                    info.file_size == file.stat().st_size, "Unexpected ZIP size, flags or file mode")
            changed = any(lo <= info.header_offset < hi for lo, hi in ranges)
            if not changed:
                old = previous.getinfo(info.filename)
                require(old.header_offset == info.header_offset and old.compress_size == info.compress_size,
                        "Unexpected relocation outside patch")
            with z.open(info) as src:
                digest = hashlib.file_digest(src, "sha256").hexdigest()
            require(digest == core.sha(file), "ZIP extraction differs from app")
            if rel.parent == ART and rel.name in art:
                require(digest == art[rel.name], "ZIP artwork differs from approved bytes")
            if changed:
                _stream(z, info, digest)
                if rel not in {core.INFO, core.EXE, SEAL} and not (rel.parent == ART and rel.name in art):
                    with previous.open(info.filename) as original:
                        require(hashlib.file_digest(original, "sha256").hexdigest() == digest,
                                "Displaced neighbour differs from donor")


def _patch(base, app, path, approved):
    core = base.core
    updates = {core.APP + "/" + str(rel): _small(app/rel) for rel in (core.INFO, core.EXE, SEAL)}
    pngs = {core.APP + "/" + str(rel): _small(app/rel) for rel in approved}
    with zipfile.ZipFile(path, "a") as z:
        ranges, start = base.rewrite(z, updates)
        changes, directory = rewrite_art(z, pngs, core.APP + "/" + str(ART) + "/",
                                         base.pack.deflate_exact, core.WHEN)
        require(start == directory, "Code patch moved original ZIP directory")
    changed = _merged([*ranges, *changes, (directory, path.stat().st_size)])
    require(sum(b-a for a, b in changed) <= MAX_REWRITE, "Unexpectedly large ZIP rewrite")
    return changed


def package_app(base, donor_app, app, path, files, art):
    """Drop-in public ZIP step for revision.archives. The ordinary kit code follows.

    The caller must already have checked ad hoc signatures and public privacy.
    Accept only the pinned build 39 public ZIP on the same local APFS volume.
    """
    if not __debug__:
        raise RuntimeError("Existing release checks require Python assertions")
    core = base.core
    donor = base.donors/base.old_name
    require(donor.resolve(strict=True) == donor.absolute() and donor.is_file() and
            donor.name == core.PACKAGE and base.old_sha == BUILD39 and core.sha(donor) == BUILD39,
            "Expected pinned build 39 archive")
    require(path.parent.resolve(strict=True) == path.parent.absolute() and
            path.parent.stat().st_dev == donor.stat().st_dev and
            not path.exists() and not path.is_symlink(), "Expected fresh local archive path")
    require(donor_app == base.here/"public"/core.APP and app.name == core.APP and
            core.inventory(app) == files and
            plistlib.loads((app/core.INFO).read_bytes())["CFBundleIdentifier"] == "local.mo.native.public",
            "Expected the verified public app")
    approved = verify_delta(donor_app, app, art)
    original = core.inventory(donor_app)
    require(len(original) == BUILD39_FILES, "Unexpected donor inventory")
    core.check_headers(donor, {core.APP + "/" + str(p) for p in original})
    with zipfile.ZipFile(donor) as z:
        base.layout.check_layout(z)
        _directory(z)
        require(z.read(core.APP + "/" + str(SEAL)) == (donor_app/SEAL).read_bytes(),
                "Original resource seal differs from pinned archive")
    # clonefile refuses to overwrite an existing destination. No copy fallback.
    base.clone(donor, path)
    try:
        require(not path.samefile(donor), "Refusing a shared inode")
        changes = _patch(base, app, path, approved)
        verify_archive(base, donor, path, app, files, changes, art)
    except BaseException:
        if path.is_file() and not path.is_symlink() and not path.samefile(donor):
            path.unlink()
        raise
    print("PASS fixed-offset public ZIP,", len(files), "digests and", len(changes),
          "ranges covering", sum(b-a for a,b in changes), "bytes", flush=True)
    return changes
