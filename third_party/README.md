# third_party: what we use

| Tool | Use | How |
|---|---|---|
| Chisle | Lower context and output | **On** for this repository: `.claude/rules/chisle.md` and a Bash output hook in `.claude/settings.json` |
| HyperFrames | Labels, counters and charts over Blender footage | `HYPERFRAMES_NO_TELEMETRY=1 npx hyperframes@0.10.83 render <dir> --format mov` |
| ffmpeg-skill | TikTok and Shorts versions, titles, loudness | `npx ffmpeg-skill edit in.mp4 -o out.mp4 --for tiktok` |
| rea-video | Study the pacing of reference videos | `rea-video decompose ref.mp4 -o out --lang en --no-stems` |

The video tools are downloaded and tested, but not wired into `blipp/` yet. `blipp/` remains the video engine (branch `claude/amazing-meitner-ammzik`, unchanged).

**Turn Chisle off:** delete `.claude/rules/chisle.md` and `.claude/settings.json`. It shortens the middle of long command output; the full text stays in `.claude/chisle/chisle-spill/`.

**Larger saving, only you can do it:** a trivial prompt used about 31,100 input tokens with your plugins and connectors, and 21,200 without. In claude.ai, turn off the ones you don't use for this work (for example Databricks, Unity, Rapier).

Everything else on the list is not used. Details: [inventory](REPOSITORY_INVENTORY.md), [video analysis](VIDEO_REPOSITORY_ANALYSIS.md), [benchmarks](OPTIMIZATION_BENCHMARKS.md).
