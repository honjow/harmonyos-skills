#!/usr/bin/env bash

set -euo pipefail

if [[ $# -lt 2 || $# -gt 4 ]]; then
  echo "Usage: $0 <recording.mp4> <output-dir> [sheet-columns] [sheet-rows]" >&2
  exit 2
fi

input="$1"
output_dir="$2"
sheet_columns="${3:-6}"
sheet_rows="${4:-6}"
ffmpeg_bin="${FFMPEG:-ffmpeg}"
ffprobe_bin="${FFPROBE:-ffprobe}"
python_bin="${PYTHON:-python3}"
script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

if [[ ! -f "$input" ]]; then
  echo "Recording does not exist: $input" >&2
  exit 2
fi
if ! [[ "$sheet_columns" =~ ^[1-9][0-9]*$ && "$sheet_rows" =~ ^[1-9][0-9]*$ ]]; then
  echo "Sheet dimensions must be positive integers." >&2
  exit 2
fi
if ! command -v "$ffmpeg_bin" >/dev/null 2>&1; then
  echo "ffmpeg is required. Set FFMPEG to an absolute executable if needed." >&2
  exit 2
fi
if ! command -v "$ffprobe_bin" >/dev/null 2>&1; then
  echo "ffprobe is required. Set FFPROBE to an absolute executable if needed." >&2
  exit 2
fi
if ! command -v "$python_bin" >/dev/null 2>&1; then
  echo "Python is required. Set PYTHON to an absolute executable if needed." >&2
  exit 2
fi
if ! "$python_bin" -c 'from PIL import Image, ImageDraw, ImageFont, features; features.check("webp") or exit(1)' >/dev/null 2>&1; then
  echo "Python Pillow with WebP support is required for lossless frames and contact sheets." >&2
  exit 2
fi
if [[ -e "$output_dir" ]] && [[ -n "$(find "$output_dir" -mindepth 1 -maxdepth 1 -print -quit 2>/dev/null)" ]]; then
  echo "Output directory is not empty: $output_dir" >&2
  exit 2
fi

"$python_bin" "$script_dir/check_artifact_space.py" "$output_dir"
video_metadata="$(mktemp)"
trap 'rm -f "$video_metadata"' EXIT

"$ffprobe_bin" -v error \
  -select_streams v:0 \
  -count_frames \
  -show_entries stream=index,codec_name,width,height,r_frame_rate,avg_frame_rate,time_base,duration,nb_frames,nb_read_frames \
  -show_entries format=duration,size \
  -of json \
  "$input" > "$video_metadata"

"$python_bin" "$script_dir/check_artifact_space.py" "$output_dir" --video-metadata "$video_metadata"
frames_dir="$output_dir/frames"
sheets_dir="$output_dir/contact-sheets"
mkdir -p "$frames_dir" "$sheets_dir"
cp "$video_metadata" "$output_dir/video-metadata.json"

"$ffprobe_bin" -v error \
  -select_streams v:0 \
  -show_entries frame=key_frame,best_effort_timestamp,best_effort_timestamp_time,pict_type \
  -of json \
  "$input" > "$output_dir/frame-metadata.json"

printf 'frame_index\tkey_frame\tpts\tpts_seconds\tpicture_type\n' \
  > "$output_dir/frame-timeline.tsv"
"$ffprobe_bin" -v error \
  -select_streams v:0 \
  -show_entries frame=key_frame,best_effort_timestamp,best_effort_timestamp_time,pict_type \
  -of csv=p=0 \
  "$input" | awk -F',' 'BEGIN { OFS="\t" } { print NR - 1, $1, $2, $3, $4 }' \
  >> "$output_dir/frame-timeline.tsv"

"$ffmpeg_bin" -hide_banner -loglevel error \
  -i "$input" \
  -map 0:v:0 \
  -fps_mode passthrough \
  -enc_time_base demux \
  -pix_fmt rgb24 -c:v ppm -f image2pipe pipe:1 | \
  "$python_bin" "$script_dir/write_webp_frames.py" "$frames_dir"

frame_count="$(find "$frames_dir" -type f -name 'frame_*.webp' | wc -l | tr -d ' ')"
timeline_count="$(awk 'NR > 1 { count += 1 } END { print count + 0 }' "$output_dir/frame-timeline.tsv")"
if [[ "$frame_count" -eq 0 || "$frame_count" -ne "$timeline_count" ]]; then
  echo "Frame extraction mismatch: images=$frame_count timeline=$timeline_count" >&2
  exit 1
fi

"$python_bin" "$script_dir/build_frame_contact_sheets.py" \
  "$frames_dir" "$sheets_dir" "$sheet_columns" "$sheet_rows"

sheet_count="$(find "$sheets_dir" -type f -name 'contact-sheet_*.jpg' | wc -l | tr -d ' ')"
printf 'input=%s\nframes=%s\ncontact_sheets=%s\ntimeline=%s\ncontact_sheet_index=%s\n' \
  "$(cd "$(dirname "$input")" && pwd -P)/$(basename "$input")" "$frame_count" "$sheet_count" "$output_dir/frame-timeline.tsv" \
  "$sheets_dir/index.tsv" \
  > "$output_dir/summary.txt"

cat "$output_dir/summary.txt"
