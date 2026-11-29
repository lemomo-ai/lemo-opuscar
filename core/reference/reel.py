#!/usr/bin/env python3
"""Reference Reels: download public Instagram Reels once, validate them, and keep them in a persistent cache.

  .venv/bin/python core/reference/reel.py get <url|id> [<url|id> …] [--cookies FILE] [--cookies-from-browser B] [--refresh] [--json]
  .venv/bin/python core/reference/reel.py import <url|id> <video file>    # a video the user downloaded or uploaded by hand
  .venv/bin/python core/reference/reel.py list | path <id> | verify [<id> …] | forget <id>

get prints the cached file's path (one per reference; --json for the metadata). A reference already in the cache is
reused, never downloaded again. Methods, in order, each validated before it counts:
  1. yt-dlp            (primary)
  2. gallery-dl        (fallback)
  3. instaloader       (fallback)
  4. embed page        (fallback: the video URL Instagram itself publishes in the public embed page)
With an authorised session (cookies) each downloader tries with it first; a session Instagram rejects (expired,
logged out, checkpoint) is reported and the method is retried anonymously. If every method fails, exit 3 with the
manual route: download the Reel yourself and `reel.py import <id> <file>`.

Never bypasses Instagram's access controls: no login automation, no password handling, no proxy rotation, no
private content without the user's own session. A private, removed or region-blocked Reel stays unavailable.

Cookies (optional, only ever the user's own logged-in session): a Netscape cookies.txt exported from their browser.
  --cookies FILE, else $LEMO_IG_COOKIES, else ~/.config/lemo-opuscar/instagram-cookies.txt if it exists.
  The file must be a regular file readable by its owner only (chmod 600); it is never copied, logged or cached.
  --cookies-from-browser chrome|firefox|safari|… lets yt-dlp read the session from the user's browser instead.

Cache: $LEMO_REF_CACHE, else $XDG_CACHE_HOME/lemo-opuscar/references, else ~/.cache/lemo-opuscar/references.
  instagram/<ID>/<ID>.mp4 + meta.json (source, method, sha256, size, duration, streams, caption…) and an index.json
  mapping sha256 → ID, so an identical video under a second ID is linked, not stored twice.
Exit: 0 ok · 1 failure · 2 usage · 3 every method failed (manual upload needed) · 4 setup (downloaders/ffprobe missing)
"""
import argparse, hashlib, html, http.cookiejar, json, os, re, shutil, stat, subprocess, sys, tempfile, time
import urllib.error, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
LIB = os.path.dirname(os.path.dirname(HERE))
BIN = os.path.dirname(sys.executable)  # the venv's bin: yt-dlp, gallery-dl live beside its python
TIMEOUT = int(os.environ.get('LEMO_REF_TIMEOUT', '150'))
ID_RE = re.compile(r'^[A-Za-z0-9_-]{5,40}$')
URL_RE = re.compile(r'instagram\.com/(?:[A-Za-z0-9_.]+/)?(?:reel|reels|p|tv)/([A-Za-z0-9_-]+)')
UA = 'lemo-opuscar-reference/1.0'


def log(*a): print('reel.py:', *a, file=sys.stderr, flush=True)


# ---------- ffmpeg (the project's 7+, via core/render/ffmpeg.sh) ----------
def ff_bin():
    try:
        r = subprocess.run(['sh', os.path.join(LIB, 'core', 'render', 'ffmpeg.sh'), 'ensure'], capture_output=True, text=True)
        d = r.stdout.strip()
        if r.returncode == 0 and d: return d
        if r.stderr.strip(): log(r.stderr.strip().splitlines()[-1])
    except OSError: pass
    p = shutil.which('ffprobe')
    return os.path.dirname(p) if p else None


# ---------- ids, cache ----------
def parse_id(s):
    m = URL_RE.search(s)
    if m: return m.group(1)
    if ID_RE.match(s): return s
    raise SystemExit(f'reel.py: not an Instagram Reel URL or ID: {s!r}')


def canonical(rid): return f'https://www.instagram.com/reel/{rid}/'


def cache_root():
    c = os.environ.get('LEMO_REF_CACHE')
    if not c:
        base = os.environ.get('XDG_CACHE_HOME') or os.path.join(os.path.expanduser('~'), '.cache')
        c = os.path.join(base, 'lemo-opuscar', 'references')
    os.makedirs(os.path.join(c, 'instagram'), exist_ok=True)
    return os.path.abspath(c)


def entry_dir(rid): return os.path.join(cache_root(), 'instagram', rid)


def read_json(p, d=None):
    try:
        with open(p, encoding='utf-8') as f: return json.load(f)
    except (OSError, ValueError): return d


def write_json(p, obj):
    tmp = p + f'.tmp{os.getpid()}'
    with open(tmp, 'w', encoding='utf-8') as f: json.dump(obj, f, indent=2, ensure_ascii=False)
    os.replace(tmp, p)


def sha256(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''): h.update(b)
    return h.hexdigest()


class Lock:
    """mkdir lock per entry, so two runs fetching the same Reel don't both download it; a dead owner's lock is taken over."""
    def __init__(self, d): self.p = d + '.lock'
    def __enter__(self):
        for i in range(900):
            try: os.mkdir(self.p); break
            except FileExistsError:
                try: pid = int(open(os.path.join(self.p, 'pid')).read())
                except (OSError, ValueError): pid = 0
                alive = False
                if pid > 0:
                    try: os.kill(pid, 0); alive = True
                    except PermissionError: alive = True
                    except OSError: pass
                if not alive and (pid > 0 or time.time() - os.path.getmtime(self.p) > 30):
                    shutil.rmtree(self.p, ignore_errors=True); continue
                if i == 0: log(f'another run is fetching this Reel; waiting ({self.p})')
                time.sleep(1)
        else: raise SystemExit(f'reel.py: {self.p} is still locked after 15 minutes; remove it if nothing is running')
        with open(os.path.join(self.p, 'pid'), 'w') as f: f.write(str(os.getpid()))
        return self
    def __exit__(self, *a): shutil.rmtree(self.p, ignore_errors=True)


# ---------- validation ----------
class Invalid(Exception): pass


def validate(path, ffdir):
    """A real, complete, decodable video: not an HTML error page, a video stream with size and duration, decodes without errors."""
    if not os.path.isfile(path): raise Invalid('no file')
    size = os.path.getsize(path)
    if size < 10_000: raise Invalid(f'only {size} bytes')
    with open(path, 'rb') as f: head = f.read(512)
    if head.lstrip()[:1] in (b'<', b'{'): raise Invalid('the file is a web page or JSON, not a video')
    if not ffdir: raise Invalid('ffprobe not available (sh core/render/ffmpeg.sh install)')
    r = subprocess.run([os.path.join(ffdir, 'ffprobe'), '-v', 'error', '-print_format', 'json', '-show_format', '-show_streams', path],
                       capture_output=True, text=True)
    if r.returncode != 0: raise Invalid('ffprobe cannot read it: ' + (r.stderr.strip().splitlines() or ['?'])[-1])
    pr = json.loads(r.stdout or '{}')
    vs = [s for s in pr.get('streams', []) if s.get('codec_type') == 'video' and s.get('disposition', {}).get('attached_pic') != 1]
    if not vs: raise Invalid('no video stream')
    v = vs[0]; dur = float(pr.get('format', {}).get('duration') or v.get('duration') or 0)
    if not (v.get('width', 0) > 0 and v.get('height', 0) > 0): raise Invalid('video stream has no frame size')
    if dur < 0.5: raise Invalid(f'duration {dur:.2f} s')
    d = subprocess.run([os.path.join(ffdir, 'ffmpeg'), '-v', 'error', '-nostdin', '-i', path, '-map', '0:v:0', '-map', '0:a?', '-f', 'null', '-'],
                       capture_output=True, text=True)
    errs = [l for l in d.stderr.splitlines() if l.strip()]
    if d.returncode != 0 or errs: raise Invalid('does not decode cleanly: ' + (errs or ['ffmpeg exit %d' % d.returncode])[-1][:200])
    a = [s for s in pr.get('streams', []) if s.get('codec_type') == 'audio']
    fr = v.get('avg_frame_rate', '0/1'); n, _, dd = fr.partition('/')
    return {'duration': round(dur, 3), 'width': v['width'], 'height': v['height'], 'video_codec': v.get('codec_name'),
            'fps': round(float(n) / float(dd), 3) if dd and float(dd) else None, 'audio_codec': a[0].get('codec_name') if a else None,
            'size': size, 'container': pr.get('format', {}).get('format_name')}


# ---------- cookies (the user's own authorised session) ----------
class Session:
    def __init__(self, path=None, browser=None, notes=None):
        self.path, self.browser, self.notes = path, browser, notes or []
    def __bool__(self): return bool(self.path or self.browser)
    def label(self): return f'session from {self.browser}' if self.browser else 'session cookies'


def load_session(arg, browser):
    if browser: return Session(browser=browser)
    path = arg or os.environ.get('LEMO_IG_COOKIES')
    explicit = bool(path)
    if not path:
        d = os.path.join(os.path.expanduser('~'), '.config', 'lemo-opuscar', 'instagram-cookies.txt')
        if not os.path.exists(d): return Session()
        path = d
    path = os.path.abspath(os.path.expanduser(path))
    try: st = os.lstat(path)
    except OSError: raise SystemExit(f'reel.py: cookies file not found: {path}')
    if not stat.S_ISREG(st.st_mode): raise SystemExit(f'reel.py: cookies file is not a regular file (symlinks are refused): {path}')
    if os.name == 'posix':
        if st.st_uid != os.getuid(): raise SystemExit(f'reel.py: cookies file is owned by another user: {path}')
        if st.st_mode & 0o077: raise SystemExit(f'reel.py: cookies file is readable by others; run: chmod 600 "{path}"')
    notes = []
    jar = http.cookiejar.MozillaCookieJar()
    try: jar.load(path, ignore_discard=True, ignore_expires=True)
    except (OSError, http.cookiejar.LoadError) as e: raise SystemExit(f'reel.py: cookies file is not in Netscape cookies.txt format: {e}')
    sid = [c for c in jar if c.name == 'sessionid' and 'instagram.com' in c.domain]
    if not sid:
        notes.append('the cookies file has no Instagram sessionid (not logged in): using it anyway, it may not help')
    elif all(c.expires and c.expires < time.time() for c in sid):
        log('the Instagram session in the cookies file has expired: log in to Instagram in your browser and export cookies.txt again. Continuing without it.')
        return Session(notes=['session expired before use'])
    log(f'using the authorised Instagram {"session" if sid else "cookies"} from {path if explicit else "~/.config/lemo-opuscar/instagram-cookies.txt"}')
    return Session(path=path, notes=notes)


# ---------- error classes ----------
AUTH = re.compile(r'login required|log in|logged in|not logged|checkpoint|challenge_required|401|sessionid|csrf|cookies? (are|is) (no longer valid|expired|invalid)|use --cookies', re.I)
RATE = re.compile(r'rate.?limit|429|too many requests|please wait a few minutes', re.I)
GONE = re.compile(r'404|not found|does not exist|no longer available|has been removed|content is not available|private', re.I)
NET = re.compile(r'tunnel connection failed|proxy|name or service not known|getaddrinfo|connection (refused|reset)|network is unreachable|ssl', re.I)
SLOW = re.compile(r'^timed out after', re.I)


def classify(text, with_session=False):
    if SLOW.search(text): return 'timeout'
    if NET.search(text): return 'network'
    # yt-dlp says "rate-limit reached or login required" for both; with a session in use it means the session was refused
    if with_session and AUTH.search(text) and not re.search(r'\b429\b|too many requests', text, re.I): return 'login-required'
    if RATE.search(text): return 'rate-limited'
    if AUTH.search(text): return 'login-required'
    if GONE.search(text): return 'unavailable'
    return 'error'


def short(text):
    lines = [l.strip() for l in text.splitlines() if l.strip() and not l.startswith('[download]')]
    errs = [l for l in lines if 'ERROR' in l or 'error' in l.lower()] or lines
    s = errs[-1] if errs else 'no output'
    return re.sub(r'(sessionid|csrftoken|ds_user_id)=[^;\s]+', r'\1=…', s)[:300]


def run(cmd, timeout=TIMEOUT):
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, stdin=subprocess.DEVNULL)
        return r.returncode, (r.stdout or '') + (r.stderr or '')
    except subprocess.TimeoutExpired: return 124, f'timed out after {timeout} s'
    except FileNotFoundError: return 127, f'{cmd[0]} is not installed'


def newest_video(d):
    vids = [os.path.join(r, f) for r, _, fs in os.walk(d) for f in fs if f.lower().endswith(('.mp4', '.mov', '.webm', '.mkv', '.m4v'))]
    return max(vids, key=os.path.getsize) if vids else None


# ---------- methods: each returns (file or None, error text, extra metadata) ----------
def m_ytdlp(rid, url, work, sess, ffdir):
    exe = os.path.join(BIN, 'yt-dlp')
    if not os.path.exists(exe): exe = shutil.which('yt-dlp') or exe
    cmd = [exe, '--no-playlist', '--no-progress', '--no-part', '--restrict-filenames', '--write-info-json', '--no-write-comments',
           '-f', 'bv*+ba/b', '--merge-output-format', 'mp4', '-o', os.path.join(work, '%(id)s.%(ext)s'), '--retries', '3']
    if ffdir: cmd += ['--ffmpeg-location', ffdir]
    if sess.path: cmd += ['--cookies', sess.path]   # yt-dlp also writes refreshed cookies back, so the session stays current
    if sess.browser: cmd += ['--cookies-from-browser', sess.browser]
    rc, out = run(cmd + [url])
    f = newest_video(work)
    info = {}
    for n in os.listdir(work):
        if n.endswith('.info.json'):
            j = read_json(os.path.join(work, n), {}) or {}
            info = {k: j.get(k) for k in ('title', 'description', 'uploader', 'channel', 'uploader_id', 'timestamp', 'duration', 'like_count', 'webpage_url') if j.get(k) is not None}
    return (f if rc == 0 else None), out, info


def m_gallerydl(rid, url, work, sess, ffdir):
    exe = os.path.join(BIN, 'gallery-dl')
    if not os.path.exists(exe): exe = shutil.which('gallery-dl') or exe
    cmd = [exe, '--no-mtime', '-D', work, '-o', 'extractor.instagram.videos=true', '-o', 'extractor.instagram.previews=false',
           '-o', 'extractor.instagram.sleep-request=1.0', '-o', 'extractor.sleep-429=10', '-R', '2', '--filter', "extension in ('mp4', 'mov', 'webm')", '--write-metadata']
    if sess.path: cmd += ['--cookies', sess.path]
    if sess.browser: cmd += ['--cookies-from-browser', sess.browser]
    rc, out = run(cmd + [url], timeout=min(TIMEOUT, 90))
    f = newest_video(work)
    return (f if rc == 0 or f else None), out, {}


INSTALOADER = r'''
import sys, http.cookiejar, instaloader
rid, work, cookies = sys.argv[1], sys.argv[2], sys.argv[3]
L = instaloader.Instaloader(dirname_pattern=work, filename_pattern="{shortcode}", download_pictures=False, download_video_thumbnails=False,
                            download_geotags=False, download_comments=False, save_metadata=False, compress_json=False, quiet=True, max_connection_attempts=2)
if cookies:
    jar = http.cookiejar.MozillaCookieJar(); jar.load(cookies, ignore_discard=True, ignore_expires=True)
    L.context._session.cookies.update(jar)
p = instaloader.Post.from_shortcode(L.context, rid)
if not p.is_video: sys.exit("not a video post")
L.download_post(p, target=work)
print("CAPTION:" + (p.caption or "").replace("\n", " ")[:2000])
print("OWNER:" + (p.owner_username or ""))
'''


def m_instaloader(rid, url, work, sess, ffdir):
    if sess.browser: return None, 'instaloader cannot read browser sessions (use --cookies FILE)', {}
    try: import instaloader  # noqa: F401
    except ImportError: return None, 'instaloader is not installed', {}
    rc, out = run([sys.executable, '-I', '-c', INSTALOADER, rid, work, sess.path or ''])
    info = {}
    for l in out.splitlines():
        if l.startswith('CAPTION:'): info['description'] = l[8:]
        if l.startswith('OWNER:'): info['uploader'] = l[6:]
    f = newest_video(work)
    return (f if rc == 0 else None), out, info


def m_embed(rid, url, work, sess, ffdir):
    """The public embed page Instagram serves for any public post carries the video's own CDN URL; read it, nothing more."""
    req = urllib.request.Request(f'https://www.instagram.com/reel/{rid}/embed/captioned/', headers={'User-Agent': UA, 'Accept': 'text/html'})
    try:
        with urllib.request.urlopen(req, timeout=30) as r: page = r.read().decode('utf-8', 'replace')
    except urllib.error.HTTPError as e: return None, f'embed page HTTP {e.code}', {}
    except (urllib.error.URLError, OSError) as e: return None, f'embed page: {e}', {}
    m = re.search(r'\\?"video_url\\?"\s*:\s*\\?"(https?:[^"\\]+(?:\\\\?/[^"\\]+)*)', page) or re.search(r'<video[^>]+src="([^"]+)"', page)
    if not m: return None, 'the embed page has no public video URL (login required or not a video)', {}
    vurl = html.unescape(m.group(1)).replace('\\/', '/').replace('\\u0026', '&')
    if not re.match(r'https://[^/]*(cdninstagram\.com|fbcdn\.net)/', vurl): return None, f'unexpected video host in embed page: {vurl[:60]}', {}
    dst = os.path.join(work, rid + '.mp4')
    try:
        with urllib.request.urlopen(urllib.request.Request(vurl, headers={'User-Agent': UA}), timeout=60) as r, open(dst, 'wb') as f:
            shutil.copyfileobj(r, f)
    except (urllib.error.URLError, OSError) as e: return None, f'embed video download: {e}', {}
    cap = re.search(r'class="Caption"[^>]*>(.*?)</div>', page, re.S)
    info = {'description': re.sub(r'<[^>]+>', ' ', html.unescape(cap.group(1))).strip()[:2000]} if cap else {}
    return dst, '', info


METHODS = [('yt-dlp', m_ytdlp), ('gallery-dl', m_gallerydl), ('instaloader', m_instaloader), ('embed-page', m_embed)]


# ---------- the cache ----------
def cached(rid, deep=False):
    d = entry_dir(rid); meta = read_json(os.path.join(d, 'meta.json'))
    if not meta: return None
    f = os.path.join(d, meta.get('file', ''))
    if not os.path.isfile(f) or os.path.getsize(f) != meta.get('size'): return None
    if deep and sha256(f) != meta.get('sha256'): return None
    return meta


def store(rid, src_file, method, info, vinfo, attempts):
    root = cache_root(); d = entry_dir(rid); os.makedirs(d, exist_ok=True)
    digest = sha256(src_file); index = read_json(os.path.join(root, 'index.json'), {}) or {}
    ext = os.path.splitext(src_file)[1].lower() or '.mp4'
    dst = os.path.join(d, rid + ext)
    twin = index.get(digest)
    twin_meta = cached(twin) if twin and twin != rid else None
    if twin_meta:   # the identical video is already cached under another ID: link to it instead of a second copy
        tf = os.path.join(entry_dir(twin), twin_meta['file'])
        try: os.link(tf, dst + '.tmp')
        except OSError: shutil.copy2(tf, dst + '.tmp')
        os.replace(dst + '.tmp', dst); os.remove(src_file)
    else:
        shutil.move(src_file, dst + '.tmp'); os.replace(dst + '.tmp', dst)
    meta = {'id': rid, 'platform': 'instagram', 'url': canonical(rid), 'file': os.path.basename(dst), 'sha256': digest,
            'method': method, 'fetched_at': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()), **vinfo,
            'source': info, 'attempts': attempts}
    if twin_meta: meta['same_video_as'] = twin
    write_json(os.path.join(d, 'meta.json'), meta)
    index.setdefault(digest, rid); write_json(os.path.join(root, 'index.json'), index)
    return meta


def fetch(rid, sess, ffdir, refresh=False):
    d = entry_dir(rid)
    with Lock(d):
        if not refresh:
            m = cached(rid, deep=True)   # size and sha256 must still match; a damaged file is fetched again
            if m:
                log(f'{rid}: cached ({m["method"]}, {m["fetched_at"]}), not downloading again')
                return m
            if os.path.exists(os.path.join(d, 'meta.json')): log(f'{rid}: cached file missing or damaged; fetching it again')
        os.makedirs(os.path.dirname(d), exist_ok=True)
        attempts, url, stop = [], canonical(rid), None
        for name, fn in METHODS:
            if stop: break
            tries = [sess, Session()] if sess else [Session()]
            if name == 'embed-page': tries = [Session()]
            for s in tries:
                if stop: break
                work = tempfile.mkdtemp(prefix=f'.{rid}-{name}-', dir=os.path.dirname(d))
                try:
                    who = s.label() if s else 'anonymous'
                    log(f'{rid}: trying {name} ({who})')
                    f, out, info = fn(rid, url, work, s, ffdir)
                    if f:
                        try:
                            vinfo = validate(f, ffdir)
                        except Invalid as e:
                            attempts.append({'method': name, 'auth': who, 'result': 'invalid', 'detail': str(e)}); log(f'{rid}: {name} file rejected: {e}'); continue
                        attempts.append({'method': name, 'auth': who, 'result': 'ok'})
                        m = store(rid, f, name, info, vinfo, attempts)
                        log(f'{rid}: ✓ {name}: {vinfo["width"]}×{vinfo["height"]}, {vinfo["duration"]:.1f} s, validated')
                        return m
                    kind = classify(out, bool(s)); detail = short(out)
                    attempts.append({'method': name, 'auth': who, 'result': kind, 'detail': detail})
                    if s and kind == 'login-required':
                        log(f'{rid}: {name}: Instagram rejected the {s.label()} (expired, logged out or not authorised). '
                            'Log in again in your browser and re-export the cookies; retrying without it.')
                    else: log(f'{rid}: {name}: {kind}: {detail}')
                    # Respect the limit: a rate limit or a blocked network applies to every method alike, so switching
                    # downloaders would only add load (or work around the limit). Stop; one delayed retry follows below.
                    if kind == 'rate-limited':
                        stop = kind; log(f'{rid}: Instagram is rate-limiting this address; not trying the other methods now')
                    elif kind == 'network':
                        stop = kind; log(f'{rid}: Instagram is unreachable from this network; other methods would fail the same way')
                finally: shutil.rmtree(work, ignore_errors=True)
        wait = int(os.environ.get('LEMO_REF_RETRY_WAIT', '60'))
        if wait > 0 and any(a['result'] == 'rate-limited' for a in attempts):
            log(f'{rid}: Instagram rate-limited the requests; waiting {wait} s and trying yt-dlp once more')
            time.sleep(wait)
            work = tempfile.mkdtemp(prefix=f'.{rid}-retry-', dir=os.path.dirname(d))
            try:
                s = sess or Session(); who = s.label() if s else 'anonymous'
                f, out, info = m_ytdlp(rid, url, work, s, ffdir)
                if f:
                    try:
                        vinfo = validate(f, ffdir)
                        attempts.append({'method': 'yt-dlp', 'auth': who, 'result': 'ok', 'detail': 'after rate-limit wait'})
                        m = store(rid, f, 'yt-dlp', info, vinfo, attempts)
                        log(f'{rid}: ✓ yt-dlp (retry): {vinfo["width"]}×{vinfo["height"]}, {vinfo["duration"]:.1f} s, validated'); return m
                    except Invalid as e: attempts.append({'method': 'yt-dlp', 'auth': who, 'result': 'invalid', 'detail': str(e)})
                else: attempts.append({'method': 'yt-dlp', 'auth': who, 'result': classify(out), 'detail': short(out) + ' (retry)'})
            finally: shutil.rmtree(work, ignore_errors=True)
        return {'id': rid, 'error': True, 'attempts': attempts}


def manual_help(rid, attempts):
    kinds = {a['result'] for a in attempts}
    why = ('Instagram is rate-limiting this address: wait a few minutes and run again' if 'rate-limited' in kinds else
           'the Reel needs a logged-in session' if 'login-required' in kinds else
           'the network blocks Instagram' if kinds == {'network'} else
           'the Reel is private, removed or unavailable' if 'unavailable' in kinds else 'every method failed')
    return (f'\n{rid}: could not be retrieved ({why}). Options:\n'
            f'  • if it needs login: export your own Instagram cookies (cookies.txt) and run again with --cookies FILE (chmod 600)\n'
            f'  • or download/upload the video yourself, then: .venv/bin/python core/reference/reel.py import {rid} <file.mp4>\n')


# ---------- commands ----------
def cmd_get(a):
    ffdir = ff_bin()
    if not ffdir: log('no ffprobe: run sh core/render/ffmpeg.sh install'); return 4
    sess = load_session(a.cookies, a.cookies_from_browser)
    for n in sess.notes: log(n)
    rc, out = 0, []
    for s in a.refs:
        rid = parse_id(s); m = fetch(rid, sess, ffdir, a.refresh)
        if m.get('error'):
            print(manual_help(rid, m['attempts']), file=sys.stderr); rc = 3; out.append(m); continue
        m['path'] = os.path.join(entry_dir(rid), m['file']); out.append(m)
        if not a.json: print(m['path'])
    if a.json: print(json.dumps(out if len(out) > 1 else out[0], indent=2, ensure_ascii=False))
    return rc


def cmd_import(a):
    ffdir = ff_bin(); rid = parse_id(a.ref)
    if not ffdir: log('no ffprobe: run sh core/render/ffmpeg.sh install'); return 4
    src = os.path.abspath(a.file)
    try: vinfo = validate(src, ffdir)
    except Invalid as e: log(f'{a.file}: not a usable video: {e}'); return 1
    d = entry_dir(rid)
    with Lock(d):
        os.makedirs(d, exist_ok=True)
        tmp = os.path.join(d, f'.import{os.getpid()}' + (os.path.splitext(src)[1].lower() or '.mp4'))
        shutil.copy2(src, tmp)
        m = store(rid, tmp, 'manual', {'imported_from': os.path.basename(src)}, vinfo, [{'method': 'manual', 'result': 'ok'}])
    print(os.path.join(d, m['file'])); return 0


def cmd_list(a):
    root = os.path.join(cache_root(), 'instagram'); n = 0
    for rid in sorted(os.listdir(root)):
        m = read_json(os.path.join(root, rid, 'meta.json'))
        if m: n += 1; print(f"{rid}\t{m.get('duration', '?')} s\t{m.get('width')}×{m.get('height')}\t{m.get('method')}\t{m.get('fetched_at')}")
    print(f'{n} reference(s) in {cache_root()}', file=sys.stderr); return 0


def cmd_path(a):
    rid = parse_id(a.ref); m = cached(rid)
    if not m: log(f'{rid} is not in the cache'); return 1
    print(os.path.join(entry_dir(rid), m['file'])); return 0


def cmd_verify(a):
    ffdir = ff_bin(); root = os.path.join(cache_root(), 'instagram'); bad = 0
    ids = [parse_id(r) for r in a.refs] or sorted(x for x in os.listdir(root) if not x.startswith('.') and not x.endswith('.lock'))
    for rid in ids:
        m = cached(rid, deep=True)
        try:
            if not m: raise Invalid('missing, or its file no longer matches the stored sha256')
            validate(os.path.join(entry_dir(rid), m['file']), ffdir); print(f'✓ {rid}')
        except Invalid as e: bad += 1; print(f'✗ {rid}: {e}')
    return 1 if bad else 0


def cmd_forget(a):
    rid = parse_id(a.ref); d = entry_dir(rid)
    if not os.path.isdir(d): log(f'{rid} is not in the cache'); return 1
    with Lock(d): shutil.rmtree(d)
    idx_p = os.path.join(cache_root(), 'index.json'); idx = read_json(idx_p, {}) or {}
    write_json(idx_p, {k: v for k, v in idx.items() if v != rid}); print(f'removed {rid}'); return 0


def main():
    p = argparse.ArgumentParser(prog='reel.py', description='Download, validate and cache reference Instagram Reels.')
    sp = p.add_subparsers(dest='cmd', required=True)
    g = sp.add_parser('get'); g.add_argument('refs', nargs='+'); g.add_argument('--cookies'); g.add_argument('--cookies-from-browser')
    g.add_argument('--refresh', action='store_true', help='download again even when cached'); g.add_argument('--json', action='store_true')
    i = sp.add_parser('import'); i.add_argument('ref'); i.add_argument('file')
    sp.add_parser('list')
    for n in ('path', 'forget'): sp.add_parser(n).add_argument('ref')
    sp.add_parser('verify').add_argument('refs', nargs='*')
    a = p.parse_args()
    return {'get': cmd_get, 'import': cmd_import, 'list': cmd_list, 'path': cmd_path, 'verify': cmd_verify, 'forget': cmd_forget}[a.cmd](a)


if __name__ == '__main__':
    sys.exit(main())
