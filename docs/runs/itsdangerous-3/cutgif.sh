#!/bin/bash
# Cut the run video into a 45-60 s GIF: each segment is "start end speed"
# (seconds into the recording). The question and the cited answer play at 1x.
set -euo pipefail
IN=$1; OUT=$2; W=${3:-960}; FPS=${4:-12}
SEGS=(
  "5.5 14.5 2"      # typing the brief and the repo
  "14.5 16.5 1"     # the connect card, token masked
  "184 199 2.5"     # the scope question, answered
  "220 240 2.5"     # the outline, the note, approve
  "242 290 4"       # the build, Follow on
  "480 484 1"       # built
  "585 589 1"       # into Signing
  "6242.5 6249 1"   # the question, typed
  "6249 6258 3"     # Claude Code reads and answers
  "6258 6266 1"     # the cited answer, wing cards
)
COLORS=${5:-96}
F=""; L=""; INS=()
for i in "${!SEGS[@]}"; do
  read -r a b s <<<"${SEGS[$i]}"
  # Seek each segment as its own input: no decoding the whole recording.
  INS+=(-ss "$a" -t "$(python3 -c "print($b-$a)")" -i "$IN")
  F+="[$i:v]setpts=(PTS-STARTPTS)/$s,fps=$FPS,scale=$W:-1:flags=lanczos[s$i];"
  L+="[s$i]"
done
N=${#SEGS[@]}
F+="${L}concat=n=$N:v=1:a=0,split[x][y];[x]palettegen=max_colors=$COLORS:stats_mode=diff[p];[y][p]paletteuse=dither=bayer:bayer_scale=4:diff_mode=rectangle"
ffmpeg -y -loglevel error "${INS[@]}" -filter_complex "$F" -loop 0 "$OUT"
ffprobe -v error -show_entries format=duration -of csv=p=0 "$OUT" 2>/dev/null || true
ls -la "$OUT"
