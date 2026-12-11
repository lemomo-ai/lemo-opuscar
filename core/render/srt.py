"""Export subtitles: python core/render/srt.py cues.json out.srt
cues.json = [{"t0": 1.2, "t1": 3.4, "text": "..."}, ...] (written by the film itself: e.g. save the timeline that drives the page's subtitles as JSON unchanged, so the .srt matches the on-screen subtitle intervals;
  what events.mjs exports is {dur, ev} (sound-effect events), not subtitles)
Overlapping adjacent subtitles are cut off automatically at the start of the next one"""
import sys, json
if len(sys.argv) < 3: print('usage: python core/render/srt.py cues.json out.srt', file=sys.stderr); sys.exit(2)
cues = sorted(json.load(open(sys.argv[1], encoding='utf-8')), key=lambda c: c['t0'])
for k in range(len(cues) - 1): cues[k]['t1'] = min(cues[k]['t1'], cues[k + 1]['t0'])
def millis(s):
    return int(round(max(0, s) * 1000))   # round before checking intervals and splitting hours/minutes/seconds
def fmt(ms):
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"
blocks = []
for c in cues:
    start, end = millis(c['t0']), millis(c['t1'])
    if start < end:
        blocks.append(f"{len(blocks) + 1}\n{fmt(start)} --> {fmt(end)}\n{c['text']}\n")
open(sys.argv[2], 'w', encoding='utf-8').write('\n'.join(blocks)); print(sys.argv[2], len(blocks), 'cues')
