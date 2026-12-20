#!/usr/bin/env python3
"""Encode the RGB frames from FFmpeg's PPM pipe without staging PNGs on disk."""
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import os
import sys

from PIL import Image


def save(path, dimensions, rgb):
    # For lossless WebP, quality controls encoding effort only.
    with Image.frombytes("RGB", dimensions, rgb) as image:
        image.save(path, format="WEBP", lossless=True, method=1, quality=20)


def encode(stream, directory):
    # Limit both encoder concurrency and outstanding full-resolution buffers.
    pending = deque()
    workers = min(8, os.cpu_count() or 1)
    with ThreadPoolExecutor(max_workers=workers) as pool:
        index = 0
        while magic := stream.readline(4):
            if magic != b"P6\n":
                raise ValueError(f"invalid PPM header at frame {index}")
            width, height = map(int, stream.readline(64).split())
            if min(width, height) < 1 or stream.readline(5) != b"255\n":
                raise ValueError(f"invalid RGB frame {index}")
            size = width * height * 3
            if len(pending) == workers:
                pending.popleft().result()
            rgb = stream.read(size)
            if len(rgb) != size:
                raise EOFError(f"incomplete RGB frame {index}")
            path = directory / f"frame_{index:06d}.webp"
            pending.append(pool.submit(save, path, (width, height), rgb))
            index += 1
        for job in pending:
            job.result()


if __name__ == "__main__":
    encode(sys.stdin.buffer, Path(sys.argv[1]))
