# Optimisation benchmarks

Measured 2026-12-31 with headless `claude -p` on copies of the Blipp code. No plugins or MCP servers. Every answer or patch was checked by script.

Four tasks: fix a planted bug, find a fault in a render log, add a small function (checked with hidden tests), and answer a git-history question. Change is relative to no tool, summed over per-task means.

## Sonnet (3 runs per task)

| Set-up | Cost | Context tokens | Output tokens | Correct |
|---|---:|---:|---:|---|
| **Chisle (rules + hook)** | **-49%** | **-32%** | **-34%** | 12/12 |
| RTK | -24% | -19% | -7% | 12/12 |
| Caveman rules | -17% | -9% | -27% | 12/12 |
| "Answer concisely." | -15% | -20% | -20% | 12/12 |
| Ponytail rules | -7% | -5% | -13% | 12/12 |

## Haiku (6 runs per task)

| Set-up | Cost | Context tokens | Output tokens | Correct |
|---|---:|---:|---:|---|
| Chisle | -6% | +11% | -15% | 24/24 |
| Chisle + RTK | -3% | +24% | +3% | 24/24 |
| Caveman | +8% | +28% | -5% | 24/24 |
| "Answer concisely." | +10% | +2% | -19% | 24/24 |
| RTK | +10% | +21% | +13% | 24/24 |
| Context Compress (hook) | +15% | +23% | +12% | 24/24 |
| Ponytail | +27% | +41% | +21% | 24/24 |
| Chisle + Ponytail | +13% | +43% | +10% | 24/24 |
| Caveman + Ponytail | +49% | +59% | +3% | 24/24 |

## Fixed outputs (12 real outputs, 55,779 tokens, no model)

| Tool | Tokens removed | Key facts lost |
|---|---:|---|
| RTK | 60% | test failure details and file names, in several cases |
| Chisle hook | 25% | middle of long listings, source and diffs; the full text is saved to a file |
| Headroom (library only) | 19% | none of those checked |
| Caveman engine | 20% | one symbol in source code |
| Context Compress | 19% | none of those checked |

Shorter output did not mean a cheaper task: an agent that misses a fact runs more commands. RTK also turned a passing `python3 -m pytest` into an import error here, by running plain `pytest` instead.

## Limits

- Small samples and short tasks. Expect different figures on long sessions; this is not a promise of 49%.
- Headroom's proxy was not tested in an agent session.
- A larger noisy-log task was run on Haiku only (4 to 5 runs); Chisle was lowest there too (-43% cost).
- The benchmark was stopped early when the scope changed. All runs together cost about $4.50 at list price.
