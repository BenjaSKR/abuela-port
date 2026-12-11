#!/usr/bin/env python3
"""Shrink the game pack without touching anything the engine has to re-import.

Only raw media that Godot plays as-is is re-encoded:
  * VIDEOS/*.ogv (the two ending cutscenes): Theora 960 px wide q4 + Vorbis 64k
  * imported textures (.godot/imported/*.ctex), without touching the importer:
      - big S3TC/DXT textures (side >= 1600 px): drop the top mip level (half resolution, lossless
        w.r.t. the remaining mips; header w/h + mip count patched)
      - the 4K sky stored as lossless WebP (RGB only): re-encode as lossy WebP q85, same size
Needs ffmpeg with libtheora + libvorbis (present on GitHub's ubuntu runners);
without it the step is skipped and the pack is left unchanged.
"""
import os, shutil, subprocess, tempfile

VIDEO_WIDTH = 960


def optimize_videos(p):
    ff = shutil.which('ffmpeg')
    if not ff:
        print('optimize_assets: ffmpeg not found, videos left as they are')
        return 0
    saved = 0
    for path in list(p.files):
        if not path.lower().endswith('.ogv'):
            continue
        old = p.files[path]
        with tempfile.TemporaryDirectory() as td:
            src, dst = os.path.join(td, 'in.ogv'), os.path.join(td, 'out.ogv')
            with open(src, 'wb') as f:
                f.write(old)
            r = subprocess.run([ff, '-v', 'error', '-y', '-i', src,
                                '-vf', 'scale=%d:-2' % VIDEO_WIDTH,
                                '-c:v', 'libtheora', '-q:v', '4', '-g', '60', '-pix_fmt', 'yuv420p',
                                '-c:a', 'libvorbis', '-b:a', '64k', '-ac', '2', dst])
            if r.returncode != 0 or not os.path.exists(dst):
                print('  ! could not re-encode %s, kept original' % path)
                continue
            new = open(dst, 'rb').read()
        if len(new) < len(old):
            p.set_file(path, new)
            saved += len(old) - len(new)
            print('  %s: %d KB -> %d KB' % (path, len(old) // 1024, len(new) // 1024))
    return saved


BLOCK = {17: 8, 18: 16, 19: 16, 20: 8, 21: 16}      # Image.Format DXT1/3/5, RGTC_R/RG
BIG_SIDE = 1600


def _lvl(w, h, f):
    return max(1, (w + 3) // 4) * max(1, (h + 3) // 4) * BLOCK[f]


def optimize_textures(p):
    import io, struct
    saved = 0
    for path in list(p.files):
        if not path.endswith('.ctex'):
            continue
        d = p.files[path]
        if d[:4] != b'GST2' or len(d) < 56:
            continue
        df, = struct.unpack('<I', d[36:40])
        w, h, mips, fmt = struct.unpack('<HHII', d[40:52])
        new = None
        if df == 0 and fmt in BLOCK and max(w, h) >= BIG_SIDE and mips >= 4:
            # layout check: levels = mips + 1, no padding
            tot, ww, hh = 0, w, h
            for _ in range(mips + 1):
                tot += _lvl(ww, hh, fmt)
                ww, hh = max(1, ww // 2), max(1, hh // 2)
            if tot != len(d) - 52:
                continue
            w2, h2 = max(1, w // 2), max(1, h // 2)
            new = (d[:8] + struct.pack('<II', w2, h2) + d[16:40] + struct.pack('<HHII', w2, h2, mips - 1, fmt)
                   + d[52 + _lvl(w, h, fmt):])
        elif df == 2 and fmt == 4 and mips == 0 and len(d) > 1024 * 1024:
            try:
                from PIL import Image
                size, = struct.unpack('<I', d[52:56])
                if size != len(d) - 56:
                    continue
                im = Image.open(io.BytesIO(d[56:])).convert('RGB')
                if im.size != (w, h):
                    continue
                b = io.BytesIO()
                im.save(b, 'WEBP', quality=85, method=4)
                webp = b.getvalue()
                new = d[:52] + struct.pack('<I', len(webp)) + webp
            except Exception as e:
                print('  ! webp re-encode failed for %s: %s' % (path, e))
                continue
        if new is not None and len(new) < len(d):
            p.set_file(path, new)
            saved += len(d) - len(new)
            print('  %s: %d KB -> %d KB' % (path.split('/')[-1][:48], len(d) // 1024, len(new) // 1024))
    return saved


def optimize(p):
    saved = optimize_videos(p) + optimize_textures(p)
    print('optimize_assets: saved %d KB' % (saved // 1024))
    return saved
