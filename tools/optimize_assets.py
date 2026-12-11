#!/usr/bin/env python3
"""Shrink the game pack without touching anything the engine has to re-import.

Only raw media that Godot plays as-is is re-encoded:
  * VIDEOS/*.ogv (the two ending cutscenes): Theora 960 px wide q4 + Vorbis 64k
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


def optimize(p):
    saved = optimize_videos(p)
    print('optimize_assets: saved %d KB' % (saved // 1024))
    return saved
