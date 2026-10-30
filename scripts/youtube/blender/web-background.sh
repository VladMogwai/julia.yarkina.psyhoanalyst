#!/usr/bin/env bash
# The capsule loop as a website background: a landscape and a portrait version without grain (the site lays grain on
# top), each as MP4 (H.264, plays everywhere) and WebM (VP9, lighter), plus a poster picture.
#
#   scripts/youtube/blender/web-background.sh [out-dir] [samples]
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
OUT="${1:-$HERE/../studio-data/blender/web}"
SAMPLES="${2:-32}"
BLENDER=/Applications/Blender.app/Contents/MacOS/Blender
export PATH=/opt/homebrew/bin:$PATH COLOURS=channel
mkdir -p "$OUT"
for v in "landscape 1920 1080" "portrait 1080 1920"; do
  set -- $v
  "$BLENDER" -b -P "$HERE/capsules.py" -- "$OUT/$1-master.mp4" "$2" "$3" 0 loop "$SAMPLES" 24 > "$OUT/$1.log" 2>&1
  frames="$OUT/$1-master-frames/f_%04d.png"
  ffmpeg -loglevel error -y -framerate 30 -i "$frames" -c:v libx264 -preset slow -crf 20 -pix_fmt yuv420p -movflags +faststart -an "$OUT/capsules-$1.mp4"
  ffmpeg -loglevel error -y -framerate 30 -i "$frames" -c:v libvpx-vp9 -crf 32 -b:v 0 -row-mt 1 -pix_fmt yuv420p -an "$OUT/capsules-$1.webm"
  ffmpeg -loglevel error -y -i "$OUT/$1-master-frames/f_0001.png" -q:v 3 "$OUT/capsules-$1-poster.jpg"
  echo "done $1"
done
cp "$HERE/web-background.html" "$OUT/index.html"  # the preview page, next to the videos
ls -la "$OUT"
