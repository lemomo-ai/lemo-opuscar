# Repository inventory

Checked and downloaded on 2026-12-31. **16 of 17 downloaded; #14 does not exist at the address given.** URLs were checked with `git ls-remote` first, then cloned in this order with full history. No repository code ran during the download.

**Kept: #1, #9, #10 and #11.** The other downloads were studied, tested, then removed at your request; nothing from them is installed or used. See [`README.md`](README.md).

The clones are not committed (they carry their own licences). Pinned commits are in [`repos.tsv`](repos.tsv):

```bash
bash third_party/fetch.sh            # the four in use
bash third_party/fetch.sh all        # all 16 that exist, to check the analysis again
```

## Video production: `video_repositories/`

| # | Repository | Commit | Last commit | Commits | Licence | What it is | Status |
|---|---|---|---|---:|---|---|---|
| 01 | [heygen-com/hyperframes](https://github.com/heygen-com/hyperframes) | `4dd2af4ff563` | 2026-12-31 | 10089 | Apache-2.0 | HTML/CSS/JS → deterministic MP4, WebM or ProRes; agent skills and a component catalogue. By HeyGen. | Downloaded |
| 02 | [OpenMontageInc/OpenMontage](https://github.com/OpenMontageInc/OpenMontage) | `cdf36a075870` | 2026-12-24 | 755 | AGPL-3.0 | Agent-driven production system: 13 pipelines, artifact schemas, craft guides, ~160 tools (mostly paid-service wrappers). The only one with Blender Python code. | Downloaded |
| 03 | [browser-use/video-use](https://github.com/browser-use/video-use) | `43cfc5668335` | 2026-10-08 | 23 | MIT | Edits recorded footage from a transcript (ElevenLabs Scribe) with FFmpeg; bundles a Manim skill. | Downloaded |
| 04 | [lemomo-ai/lemo-opuscar](https://github.com/lemomo-ai/lemo-opuscar) | `439b98af08b0` | 2026-11-26 | 151 | MIT code, CC BY-NC 4.0 docs | 99 film styles made in code, a directing guide, audio and render tools. **Upstream of this repository.** | Downloaded |
| 05 | [Vincentwei1021/video-shotcraft](https://github.com/Vincentwei1021/video-shotcraft) | `7c8f06b67208` | 2026-12-29 | 191 | Apache-2.0 (Remotion has its own licence) | 150 Remotion motion shots for product and UI promos, 16:9. | Downloaded |
| 06 | [latent-spaces/brag](https://github.com/latent-spaces/brag) | `51a7c5adb8d8` | 2026-12-21 | 87 | MIT | `/brag` skill: 20-second launch video for a software project, built on HyperFrames. | Downloaded |
| 07 | [zhouxiaoka/autoclip](https://github.com/zhouxiaoka/autoclip) | `3cb261fb96c9` | 2026-12-31 | 2185 | MIT | Cuts long recordings and streams into short clips; desktop app, CLI, MCP. | Downloaded |
| 08 | [nexu-io/openmotion](https://github.com/nexu-io/openmotion) | `7390abc9237e` | 2026-12-29 | 997 | Apache-2.0 | Motion studio for recreating brand videos, built on HyperFrames; defaults to a hosted cloud service. | Downloaded |
| 09 | [JuneYaooo/rea-video](https://github.com/JuneYaooo/rea-video) | `52d2e0a20072` | 2026-12-29 | 372 | Apache-2.0 | Breaks a reference video down shot by shot into VIDEO.md and a report. | Downloaded |
| 10 | [kajisho5/ffmpeg-skill](https://github.com/kajisho5/ffmpeg-skill) | `ae84a72ee31b` | 2026-12-31 | 1302 | MIT | One-command FFmpeg editing in Rust, with self-checks; CLI, skill and MCP. | Downloaded |

## Claude Code optimisation: `claude_optimization/`

| # | Repository | Commit | Last commit | Commits | Licence | What it is | Status |
|---|---|---|---|---:|---|---|---|
| 11 | [JayPokale/Chisle](https://github.com/JayPokale/Chisle) | `801235ad15b4` | 2026-12-28 | 388 | MIT | Terse-output rules plus hooks that shorten tool output. Began as a merge of Caveman and Ponytail. | Downloaded |
| 12 | [JuliusBrussee/caveman](https://github.com/JuliusBrussee/caveman) | `95227c7c981a` | 2026-12-22 | 2081 | Apache-2.0 (older parts MIT) | Terse voice skill, plus a separate compression proxy, model router and script runner. | Downloaded |
| 13 | [rtk-ai/rtk](https://github.com/rtk-ai/rtk) | `33b7d8bbf049` | 2026-12-31 | 3207 | Apache-2.0 (optional proxy: BUSL-1.1) | Rust binary; a hook rewrites shell commands so their output is filtered. | Downloaded |
| 14 | [ggozad/Headroom](https://github.com/ggozad/Headroom) | n/a | n/a | n/a | n/a | Unknown | **Failed: not found** |
| 15 | [DietrichGebert/ponytail](https://github.com/DietrichGebert/ponytail) | `c01848810e99` | 2026-12-14 | 396 | MIT | Prompt rules for the smallest complete code change, with review and audit commands. | Downloaded |
| 16 | [headroomlabs-ai/headroom](https://github.com/headroomlabs-ai/headroom) | `0e2855d7edc9` | 2026-12-30 | 4089 | Apache-2.0 | Compression library, proxy and MCP server for everything an agent reads. | Downloaded |
| 17 | [Open330/context-compress](https://github.com/Open330/context-compress) | `59fae35a7b38` | 2026-09-12 | 90 | MIT | MCP server and hook: runs commands in a sandbox, returns filtered output, optional search index. | Downloaded |

## Notes on identity

- **#14 `ggozad/Headroom`:** GitHub reports no such repository for this account (deleted, renamed, private, or never existed; these look the same from outside). A web search found no project of that name by that owner, and no other downloaded repository mentions it. Nothing was substituted. #16 is a different project by a different owner that shares the name.
- **#4 `lemo-opuscar`:** this repository is a fork of it, and already contains its newest commit (`439b98af08b0`). The copy here is only for reference.
- **#2 `OpenMontage`:** its README still tells you to clone from `calesthio/OpenMontage`, the project's earlier address. The history in the clone you asked for is complete (755 commits, 152 authors).
- **#13 `rtk`:** an unrelated crate named `rtk` exists on crates.io. Install only from this repository's releases, Homebrew or winget.
- **#8 `openmotion` and #6 `brag`** both depend on #1 HyperFrames, so they add a layer on top of it instead of a different engine.
- **Large files:** Git LFS downloads were skipped. Where a repository keeps sample media in LFS, the clone holds pointer files.
