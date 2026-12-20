#!/usr/bin/env python3
"""Build ordered, visibly numbered contact sheets from lossless WebP or legacy PNG frames."""

from __future__ import annotations

import argparse
import math
from pathlib import Path
import re

from PIL import Image, ImageDraw, ImageFont


FRAME_PATTERN = re.compile(r"^frame_(\d{6})\.(?:webp|png)$")


def positive_integer(value: str) -> int:
    parsed = int(value)
    if parsed <= 0:
        raise argparse.ArgumentTypeError("value must be a positive integer")
    return parsed


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Build ordered, numbered JPEG contact sheets from sequential WebP or PNG files."
    )
    parser.add_argument("frames_dir", type=Path)
    parser.add_argument("output_dir", type=Path)
    parser.add_argument("columns", type=positive_integer)
    parser.add_argument("rows", type=positive_integer)
    parser.add_argument("--cell-width", type=positive_integer, default=260)
    return parser.parse_args()


def load_font() -> ImageFont.ImageFont:
    try:
        return ImageFont.load_default(size=20)
    except TypeError:
        return ImageFont.load_default()


def collect_frames(frames_dir: Path) -> list[Path]:
    frames = sorted(p for p in frames_dir.glob("frame_*") if p.suffix in {".webp", ".png"})
    if not frames:
        raise RuntimeError(f"no WebP or PNG frames found in {frames_dir}")
    for expected_index, frame in enumerate(frames):
        match = FRAME_PATTERN.fullmatch(frame.name)
        if not match or int(match[1]) != expected_index or frame.suffix != frames[0].suffix:
            raise RuntimeError(
                f"frames must be contiguous from frame_000000{frames[0].suffix}; got {frame.name} "
                f"at index {expected_index}"
            )
    return frames


def main() -> None:
    args = parse_args()
    frames = collect_frames(args.frames_dir)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    if any(args.output_dir.iterdir()):
        raise RuntimeError(f"output directory must be empty: {args.output_dir}")

    margin = 8
    padding = 8
    label_padding = 5
    font = load_font()
    with Image.open(frames[0]) as first:
        source_width, source_height = first.size
    cell_width = args.cell_width
    rendered_height = max(1, round(source_height * cell_width / source_width))
    label_bounds = ImageDraw.Draw(Image.new("RGB", (1, 1))).textbbox(
        (0, 0), "frame 000000", font=font
    )
    label_height = label_bounds[3] - label_bounds[1] + label_padding * 2
    cell_height = label_height + rendered_height
    sheet_width = margin * 2 + args.columns * cell_width + (args.columns - 1) * padding
    sheet_height = margin * 2 + args.rows * cell_height + (args.rows - 1) * padding
    frames_per_sheet = args.columns * args.rows
    sheet_count = math.ceil(len(frames) / frames_per_sheet)
    index_rows = ["sheet\tfirst_frame\tlast_frame\n"]

    for sheet_index in range(sheet_count):
        first_index = sheet_index * frames_per_sheet
        last_index = min(first_index + frames_per_sheet, len(frames)) - 1
        sheet = Image.new("RGB", (sheet_width, sheet_height), (24, 24, 24))
        draw = ImageDraw.Draw(sheet)
        for frame_index in range(first_index, last_index + 1):
            cell_index = frame_index - first_index
            row = cell_index // args.columns
            column = cell_index % args.columns
            x = margin + column * (cell_width + padding)
            y = margin + row * (cell_height + padding)
            with Image.open(frames[frame_index]) as source:
                rendered = source.convert("RGB").resize(
                    (cell_width, cell_height), Image.Resampling.LANCZOS
                )
            sheet.paste(rendered, (x, y + label_height))
            label = f"frame {frame_index:06d}"
            draw.text(
                (x + label_padding, y + label_padding),
                label,
                fill=(255, 255, 255),
                font=font,
            )
        output = args.output_dir / f"contact-sheet_{sheet_index + 1:03d}.jpg"
        sheet.save(output, format="JPEG", quality=92, subsampling=0)
        index_rows.append(
            f"{output.name}\t{first_index}\t{last_index}\n"
        )

    (args.output_dir / "index.tsv").write_text("".join(index_rows), encoding="utf-8")
    print(f"frames={len(frames)} contact_sheets={sheet_count}")


if __name__ == "__main__":
    main()
