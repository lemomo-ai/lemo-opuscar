#!/usr/bin/env bash
# Downloads the third-party repositories in order, with full Git history, at the pinned commits in repos.tsv.
# Runs no code from them: no install scripts, hooks, submodules or LFS downloads. Safe to re-run; existing folders are kept.
#   bash third_party/fetch.sh            all
#   bash third_party/fetch.sh video|opt  one collection
#   SHALLOW=1 …                        without history (much smaller)
cd "$(dirname "$0")" || exit 1
export GIT_LFS_SKIP_SMUDGE=1 GIT_TERMINAL_PROMPT=0
want=${1:-used} failed=0
used=" 01 09 10 11 "
while IFS=$'\t' read -r set num dir repo sha; do
  case $set in \#*|'') continue;; esac
  case $want in all) ;; used) [[ $used == *" $num "* ]] || continue ;; *) [ "$want" = "$set" ] || continue ;; esac
  [ "$sha" = UNAVAILABLE ] && continue
  [ "$set" = video ] && base=video_repositories || base=claude_optimization
  dest=$base/$dir
  if [ -d "$dest/.git" ]; then echo "$num keep   $dest"; continue; fi
  if [ -n "$SHALLOW" ]; then
    git init -q "$dest" && git -C "$dest" remote add origin "https://github.com/$repo" &&
      git -C "$dest" fetch -q --depth 1 origin "$sha" && git -C "$dest" checkout -q FETCH_HEAD
  else
    git clone -q "https://github.com/$repo" "$dest" && git -C "$dest" checkout -q "$sha"
  fi && echo "$num ok     $dest" || { echo "$num FAILED $repo"; rm -rf "$dest"; failed=1; }
done < repos.tsv
exit $failed
