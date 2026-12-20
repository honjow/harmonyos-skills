"""Reserve host storage before starting an evidence-producing operation."""
import argparse
import json
import shutil
from pathlib import Path

GIB = 1024 ** 3
RESERVE = 32 * GIB


def require_space(output: Path, planned_bytes: int = GIB) -> None:
    volume_path = output.resolve()
    while not volume_path.exists():
        volume_path = volume_path.parent
    free = shutil.disk_usage(volume_path).free
    required = RESERVE + planned_bytes
    if free < required:
        raise RuntimeError(f"Artifact volume has {free / GIB:.1f} GiB free, needs "
                           f"{required / GIB:.1f} GiB including the 32 GiB host reserve. "
                           "Choose an output volume with sufficient space.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--video-metadata", type=Path)
    args = parser.parse_args()
    try:
        planned = GIB
        if args.video_metadata:
            stream = json.loads(args.video_metadata.read_text())["streams"][0]
            width, height, frames = (int(stream[key]) for key in ("width", "height", "nb_read_frames"))
            if min(width, height, frames) < 1:
                raise ValueError("Recording has no countable video frames")
            # Allow for full-resolution lossless frames, contact sheets and file overhead.
            planned = max(planned, width * height * frames * 5)
        require_space(args.output, planned)
    except (OSError, RuntimeError, ValueError, KeyError, IndexError) as error:
        parser.exit(1, f"{error}\n")
