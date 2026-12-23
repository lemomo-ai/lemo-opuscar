#!/bin/sh
# Tests plugin/skills/lemo-opuscar/scripts/setup.sh on a small stand-in library, offline: sh tools/test_setup.sh [setup.sh]
# git is real, except where a test makes one call fail or die; npm, node and uv are stand-ins, so nothing is installed.
# The working folder is left in the temporary folder (its path is printed) to look into after a failure.
cd "$(dirname "$0")/.." || exit 1
SETUP=${1:-$PWD/plugin/skills/lemo-opuscar/scripts/setup.sh}
T=$(mktemp -d "${TMPDIR:-/tmp}/lemo setup XXXXXX") || exit 1
cd "$T" || exit 1
unset LEMO_OPUSCAR_HOME; REAL_GIT=$(command -v git); export REAL_GIT T
bad=0
ok() { if eval "$2"; then echo "✓ $1"; else echo "✗ $1"; bad=1; fi; }

# the stand-in library
mkdir -p src/core/render src/styles/a/demo src/styleboard
echo guide > src/AGENTS.md; echo x > src/core/render/r.mjs; echo s > src/styles/a/STYLE.md; echo d > src/styles/a/demo/film.js
echo p > src/styles/a/poster.jpg; echo b > src/styleboard/b; echo '{}' > src/package.json; echo '{}' > src/package-lock.json; echo numpy > src/requirements.txt
printf '/.lemo-*\nnode_modules/\n.venv/\n' > src/.gitignore
commit() { git -C src add -A 2>/dev/null; git -C src -c user.name=t -c user.email=t@example.invalid commit -qm "$1"; }
git init -q src; git -C src symbolic-ref HEAD refs/heads/main; commit one
# file:// makes git honour --depth; Windows git wants file:///C:/…
if command -v cygpath >/dev/null; then url=/$(cygpath -m "$T/src"); else url=$T/src; fi
LEMO_OPUSCAR_REPO="file://$(echo "$url" | sed 's/ /%20/g')"; export LEMO_OPUSCAR_REPO

# git that kills the setup run (KILL_AT) or fails (FAIL_AT) at a matching call
mkdir gitbin bin
cat > gitbin/git <<'X'
#!/bin/sh
if [ -n "$KILL_AT" ]; then case "$*" in *"$KILL_AT"*) kill -9 "$(cat "$PIDFILE")"; exit 1 ;; esac; fi
if [ -n "$FAIL_AT" ]; then case "$*" in *"$FAIL_AT"*) echo "fatal: stand-in network error" >&2; exit 1 ;; esac; fi
exec "$REAL_GIT" "$@"
X
# npm, node, uv: node's browser step is the critical section, where two runs must never meet
cat > bin/npm <<'X'
#!/bin/sh
mkdir -p node_modules
X
cat > bin/node <<'X'
#!/bin/sh
case "$1" in -p) echo 24; exit ;; -v) echo v24; exit ;; esac
mkdir "$T/busy" 2>/dev/null || { echo overlap >> "$T/overlap"; exit 0; }
sleep 1; echo run >> "$T/runs"; rmdir "$T/busy"
X
cat > bin/uv <<'X'
#!/bin/sh
[ "$1" = venv ] || exit 0
mkdir -p .venv/bin; printf '#!/bin/sh\necho Python 3.12.0\n' > .venv/bin/python; chmod +x .venv/bin/python
X
chmod +x gitbin/git bin/*
setup() { home=$1; shift; LEMO_OPUSCAR_HOME="$T/$home" sh "$SETUP" "$@"; }
broken() { # broken <home> <VAR=call>: a run with the stand-in git
  LEMO_OPUSCAR_HOME="$T/$1" PIDFILE="$T/$1.pid" PATH="$T/gitbin:$PATH" env "$2" sh -c 'echo $$ > "$PIDFILE"; exec sh "$0"' "$SETUP" > "$1.out" 2>&1
}

# downloads
broken cut "KILL_AT=sparse-checkout set --no-cone"
ok "a killed first download is incomplete" '[ ! -d cut/core ]'
setup cut > cut2.out 2>&1; rc=$?
ok "the next run completes it" '[ $rc = 0 ] && [ -f cut/core/render/r.mjs ] && grep -q ^LIB= cut2.out'
ok "it is still our own clone (gets updates)" '[ "$(git -C cut config lemo.managed)" = true ]'
broken net "FAIL_AT=sparse-checkout set --no-cone"; rc=$?
ok "a failed download stops with the reason" '[ $rc != 0 ] && ! grep -q ^LIB= net.out && grep -q "stand-in network error" net.out'
ok "and does not fetch the whole library" '[ ! -d net/styleboard ]'

# updates
setup lib demo a > lib1.out 2>&1
ok "demo adds the demo source, the gallery stays out" '[ -f lib/styles/a/demo/film.js ] && [ ! -d lib/styleboard ]'
echo mine >> lib/AGENTS.md; echo two > src/core/render/new.mjs; commit two
setup lib > lib2.out 2>&1; rc=$?
ok "an edited library file survives, with a warning" '[ $rc = 0 ] && grep -q mine lib/AGENTS.md && grep -q "    AGENTS.md" lib2.out'
git -C lib reset -q --hard; echo '{"npm":1}' > lib/package-lock.json
setup lib > lib3.out 2>&1
ok "without edits the update arrives (package-lock.json doesn't count)" '[ -f lib/core/render/new.mjs ]'
ok "the demo stays after an update" '[ -f lib/styles/a/demo/film.js ]'

# the deps lock
PATH="$T/bin:$PATH"; export PATH
dead=$(sh -c 'echo $$')
mkdir lib/.lemo-deps.lock; echo "$dead" > lib/.lemo-deps.lock/pid
for i in 1 2 3 4; do (setup lib deps > "deps$i.out" 2>&1; echo $? > "deps$i.rc") & done; wait
ok "four runs clear a dead run's lock and take turns" '[ "$(cat deps?.rc | tr -d "\n")" = 0000 ] && [ ! -e overlap ] && [ "$(grep -c run runs)" = 4 ]'
mkdir lib/.lemo-deps.lock
setup lib deps > blank.out 2>&1 & run=$!
n=0; while kill -0 $run 2>/dev/null && [ $n -lt 40 ]; do sleep 1; n=$((n + 1)); done
ok "a lock without a pid is cleared" '! kill -0 $run 2>/dev/null && grep -q ^LIB= blank.out'
kill $run 2>/dev/null
ok "no lock is left behind" '[ ! -e lib/.lemo-deps.lock ] && [ ! -e lib/.lemo-deps.lock.takeover ]'

echo "working folder: $T"
[ $bad = 0 ] && echo "all passed" || { echo "FAILED"; exit 1; }
