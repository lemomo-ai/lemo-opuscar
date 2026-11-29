#!/bin/sh
# Project-managed ffmpeg 7+: find it, check it, install a static build when the machine's ffmpeg is too old or missing.
#   sh core/render/ffmpeg.sh ensure    print the bin folder of an ffmpeg 7+ (installing one if needed); exit 1 if none
#   sh core/render/ffmpeg.sh install   install (or reinstall) the project static build, then check it
#   sh core/render/ffmpeg.sh check     report which ffmpeg the tools use, its version and the compatibility test
#   sh core/render/ffmpeg.sh path      print the bin folder of an ffmpeg 7+ without installing; exit 1 if none
# The build lives in $LIB/.tools/ffmpeg (ignored by git; LEMO_FFMPEG_HOME moves it). The render tools (video.mjs, mux.sh,
# tts_zh.py, reel.py) call `ensure` and put that folder first on PATH, so a new clone or a fresh container installs it
# on first use without any manual step. LEMO_FETCH=0 forbids the download (ensure then fails with the command to run).
# Sources, both checksum-verified: BtbN/FFmpeg-Builds GitHub release (sha256), else johnvansickle.com (md5). Linux x86_64/arm64.
# Other systems: install ffmpeg 7+ yourself (macOS: brew install ffmpeg); a system ffmpeg 7+ on PATH is used as it is.
set -e
LC_ALL=C; export LC_ALL
LIB=$(cd "$(dirname "$0")/../.." && pwd -P)
DEST=${LEMO_FFMPEG_HOME:-$LIB/.tools/ffmpeg}
MIN=7
log() { echo "ffmpeg.sh: $*" >&2; }
die() { log "$*"; exit 1; }

# major version of an ffmpeg binary; empty for git builds ("N-12345-g…"), which are treated as new enough (as mux.sh does)
major() { "$1" -version 2>/dev/null | sed -n '1s/^ffmpeg version n\{0,1\}\([0-9][0-9]*\)\..*/\1/p'; }
runs() { "$1" -version >/dev/null 2>&1; }
new_enough() { runs "$1" || return 1; _v=$(major "$1"); [ -z "$_v" ] || [ "$_v" -ge $MIN ]; }
# usable = ffmpeg 7+ with an ffprobe beside it
usable_dir() { [ -x "$1/ffmpeg" ] && [ -x "$1/ffprobe" ] && new_enough "$1/ffmpeg" && runs "$1/ffprobe"; }

resolve() {   # prints the bin folder to use, project build first, then the system's
  if usable_dir "$DEST/bin"; then echo "$DEST/bin"; return 0; fi
  _f=$(command -v ffmpeg 2>/dev/null || true)
  if [ -n "$_f" ]; then _d=$(dirname "$_f"); usable_dir "$_d" && { echo "$_d"; return 0; }; fi
  return 1
}

# the features the pipeline relies on: x264 + AAC encode, loudnorm (two-pass), alimiter, ebur128, concat demuxer
compat() {
  _b=$1; _t=$(mktemp -d "${TMPDIR:-/tmp}/lemo-ffcheck.XXXXXX")
  "$_b/ffmpeg" -v error -y -f lavfi -i testsrc2=size=320x240:rate=24:duration=1 -f lavfi -i sine=frequency=440:duration=1 \
    -af "loudnorm=I=-14:TP=-1.2:LRA=11,alimiter=limit=0.83:level=false" -c:v libx264 -pix_fmt yuv420p -c:a aac -shortest "$_t/t.mp4" 2>"$_t/err" \
    || { log "compatibility test failed (x264/aac/loudnorm/alimiter): $(tail -2 "$_t/err")"; rm -rf "$_t"; return 1; }
  "$_b/ffmpeg" -hide_banner -nostats -i "$_t/t.mp4" -af ebur128 -f null - 2>&1 | grep -q 'Integrated loudness' \
    || { log "compatibility test failed (ebur128)"; rm -rf "$_t"; return 1; }
  printf "file 't.mp4'\nfile 't.mp4'\n" > "$_t/l.txt"
  (cd "$_t" && "$_b/ffmpeg" -v error -y -f concat -safe 0 -i l.txt -c copy c.mp4) || { log "compatibility test failed (concat)"; rm -rf "$_t"; return 1; }
  _d=$("$_b/ffprobe" -v error -show_entries format=duration -of csv=p=0 "$_t/c.mp4")
  rm -rf "$_t"
  awk -v d="$_d" 'BEGIN { exit !(d > 1.8 && d < 2.3) }' || { log "compatibility test failed (ffprobe read $_d s, expected 2 s)"; return 1; }
}

sha256() { if command -v sha256sum >/dev/null; then sha256sum "$1" | cut -d' ' -f1; else shasum -a 256 "$1" | cut -d' ' -f1; fi; }
md5() { if command -v md5sum >/dev/null; then md5sum "$1" | cut -d' ' -f1; else md5 -q "$1"; fi; }
fetch() { curl -fsSL --retry 3 --retry-delay 2 -o "$2" "$1"; }

install_build() {
  [ "$(uname -s)" = Linux ] || die "no static build for $(uname -s) here: install ffmpeg $MIN+ yourself (macOS: brew install ffmpeg) and put it on PATH"
  case "$(uname -m)" in
    x86_64|amd64) btbn=linux64; jvs=amd64 ;;
    aarch64|arm64) btbn=linuxarm64; jvs=arm64 ;;
    *) die "no static build for $(uname -m): install ffmpeg $MIN+ yourself" ;;
  esac
  command -v curl >/dev/null || die "curl is needed to download ffmpeg"
  command -v xz >/dev/null || tar --help 2>&1 | grep -q -- '-J' || die "xz is needed to unpack the ffmpeg build"
  mkdir -p "$DEST"
  tmp=$(mktemp -d "$DEST/.part.XXXXXX"); trap 'rm -rf "$tmp"' EXIT
  got=""
  # 1. BtbN release builds: asset names follow the current releases (n8.1, n9.1…), so read them from checksums.sha256
  #    and take the oldest maintained major >= 7 (the most settled one); its sha256 comes from the same file
  B=${LEMO_FFMPEG_BTBN_URL:-https://github.com/BtbN/FFmpeg-Builds/releases/download/latest}   # override = a mirror
  if fetch "$B/checksums.sha256" "$tmp/sums" 2>/dev/null; then
    line=$(grep -E "  ffmpeg-n[0-9]+\.[0-9]+-latest-$btbn-gpl-[0-9.]+\.tar\.xz$" "$tmp/sums" \
      | awk '{ n=$2; sub(/^ffmpeg-n/, "", n); split(n, v, "."); if (v[1] + 0 >= '"$MIN"') print v[1] * 1000 + v[2], $0 }' | sort -n | head -1 | cut -d' ' -f2-)
    if [ -n "$line" ]; then
      want=$(echo "$line" | awk '{print $1}'); name=$(echo "$line" | awk '{print $2}')
      log "downloading $name (BtbN/FFmpeg-Builds)"
      if fetch "$B/$name" "$tmp/ff.tar.xz" && [ "$(sha256 "$tmp/ff.tar.xz")" = "$want" ]; then got="BtbN/FFmpeg-Builds $name sha256:$want"
      else log "BtbN download failed or its sha256 did not match; trying the next source"; rm -f "$tmp/ff.tar.xz"; fi
    fi
  else log "could not read the BtbN checksum list; trying the next source"; fi
  # 2. johnvansickle.com release build, md5-verified
  if [ -z "$got" ]; then
    J=https://johnvansickle.com/ffmpeg/releases/ffmpeg-release-$jvs-static.tar.xz
    log "downloading $J"
    if fetch "$J.md5" "$tmp/md5" && fetch "$J" "$tmp/ff.tar.xz" && [ "$(md5 "$tmp/ff.tar.xz")" = "$(cut -d' ' -f1 "$tmp/md5")" ]; then got="johnvansickle.com ffmpeg-release-$jvs-static md5:$(cut -d' ' -f1 "$tmp/md5")"
    else die "could not download a verified ffmpeg build (offline, or both sources changed). Install ffmpeg $MIN+ yourself and put it on PATH"; fi
  fi
  mkdir "$tmp/x"; tar -xJf "$tmp/ff.tar.xz" -C "$tmp/x" || die "could not unpack the ffmpeg build"
  ff=$(find "$tmp/x" -type f -name ffmpeg -perm -u+x | head -1); fp=$(find "$tmp/x" -type f -name ffprobe -perm -u+x | head -1)
  [ -n "$ff" ] && [ -n "$fp" ] || die "the ffmpeg build has no ffmpeg/ffprobe binaries"
  mkdir "$tmp/bin"; mv "$ff" "$fp" "$tmp/bin/"
  new_enough "$tmp/bin/ffmpeg" || die "the downloaded ffmpeg does not run here or is older than $MIN: $("$tmp/bin/ffmpeg" -version 2>&1 | head -1)"
  compat "$tmp/bin" || die "the downloaded ffmpeg failed the compatibility test"
  { echo "source: $got"; echo "installed: $(date -u +%Y-%m-%dT%H:%M:%SZ)"; "$tmp/bin/ffmpeg" -version | head -1; } > "$tmp/bin/BUILD.txt"
  # swap in atomically enough: the old bin folder goes away only after the new one is complete and tested
  rm -rf "$DEST/bin.old"; [ ! -e "$DEST/bin" ] || mv "$DEST/bin" "$DEST/bin.old"
  mv "$tmp/bin" "$DEST/bin"; rm -rf "$DEST/bin.old"
  log "installed $("$DEST/bin/ffmpeg" -version | head -1 | cut -d' ' -f1-3) into $DEST/bin"
}

# one install at a time per destination (two renders starting together would otherwise race)
with_lock() {
  mkdir -p "$DEST"; lk=$DEST/.install.lock; n=0
  until mkdir "$lk" 2>/dev/null; do
    p=$(cat "$lk/pid" 2>/dev/null || true)
    if [ -n "$p" ] && ! kill -0 "$p" 2>/dev/null; then rm -rf "$lk"; continue; fi
    n=$((n + 1)); [ $n -lt 600 ] || die "$lk is still there after 10 minutes: remove it if no install is running"; sleep 1
  done
  echo $$ > "$lk/pid"
  if "$@"; then rc=0; else rc=$?; fi
  rm -rf "$lk"; return $rc
}

case "$1" in
  path) resolve || exit 1 ;;
  ensure)
    if d=$(resolve); then echo "$d"; exit 0; fi
    [ "${LEMO_FETCH:-1}" != 0 ] || die "ffmpeg $MIN+ not found and LEMO_FETCH=0: run 'sh core/render/ffmpeg.sh install'"
    sys=$(command -v ffmpeg 2>/dev/null || true)
    log "${sys:+the system ffmpeg is $("$sys" -version 2>/dev/null | head -1 | cut -d' ' -f3) (needs $MIN+); }installing a project build (one time, ~80 MB)"
    (with_lock sh "$0" install-unlocked) >&2 || exit 1
    resolve || die "install finished but no usable ffmpeg was found in $DEST/bin" ;;
  install) with_lock sh "$0" install-unlocked ;;
  install-unlocked) install_build ;;
  check)
    d=$(resolve) || { sys=$(command -v ffmpeg 2>/dev/null || true); die "no ffmpeg $MIN+ (system: ${sys:-none}${sys:+, $("$sys" -version 2>/dev/null | head -1 | cut -d' ' -f3)}); run 'sh core/render/ffmpeg.sh install'"; }
    echo "ffmpeg:  $d/ffmpeg ($("$d/ffmpeg" -version | head -1 | cut -d' ' -f3))"
    echo "ffprobe: $d/ffprobe"
    case "$d" in "$DEST"/*) echo "kind:    project build ($(sed -n 1p "$d/BUILD.txt" 2>/dev/null))" ;; *) echo "kind:    system" ;; esac
    compat "$d" && echo "compat:  ✓ x264 · aac · loudnorm · alimiter · ebur128 · concat" ;;
  *) echo "usage: sh core/render/ffmpeg.sh ensure|install|check|path" >&2; exit 2 ;;
esac
