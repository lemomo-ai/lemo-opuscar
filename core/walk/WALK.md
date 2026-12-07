# LegWalk: a walking skill for full-body characters

Made by CAS Consulting for Lemo-Opuscar films. Any standing, full-body character picture (a 3D render, a painted figure, a cut-out; RGBA) can take **one step after the other**:

1. the **left** leg lifts, the **knee bends**, the foot rises, and the foot is put down **one step ahead**;
2. then the **right** leg does the same.

After the last step both feet stand together again. No skeleton file, no extra assets: the picture is cut at the hip into a still upper body and two legs, and each leg is three pieces (thigh · calf · foot), blended softly at the joints, then bent by two-bone geometry. It draws on a canvas 2D context, is deterministic (`render(t)` safe) and needs only `/core/walk/legwalk.js`.

## Use

```html
<script src="/core/walk/legwalk.js"></script>          <!-- absolute URL in skill mode -->
```
```js
const rig = LegWalk.rig(img, { hipY: 830 });           // once per character (see "Rigging")
// every frame:
const w  = LegWalk.walk(phase, N);                      // phase 0…N: N steps, left first; w.p = body progress 0…1
const cv = LegWalk.render(img, rig, w, { view: 'front' });   // a canvas, same size as img, with the legs in that pose
// move the character yourself:  x = lerp(x0, x1, w.p)   (and scale/foot-y for a walk toward the camera)
```

`phase` comes from the film clock, **in a straight line**: `phase = N * seg(t, tStart, tEnd)`. Never ease or step the clock per stride (no `smoothstep` on each step, no stop between steps): that is what makes a walk jerk. The smoothness is built into `walk()`:

- **The body glides.** It travels `w.D` strides along a curve with continuous speed: it eases in over the first step, keeps a steady pace through the middle, and eases out over the last (`w.p` is the same, 0…1).
- **Each foot is planted in the world** while it carries weight (`o = world place − body travel`), so there is no skating; the swinging foot leaves and lands with zero speed relative to the ground.
- **One leg is always in contact**, and the steps overlap with no pause between them.
- **Smooth body motion is provided**: `w.bob` (0…1, one smooth dip per step; use `hop ≈ 7 px * w.bob`) and `w.sway` (−1…1, a lean from side to side across the walk; use `lean ≈ .02 * w.sway`). Do not build your own from `sin(π·f)` per step: its corners show at every footfall.
- **Move the figure by `w.p` only**, with one continuous path (`x = lerp(x0, x1, w.p)`), the same for scale and foot position on screen. Make the total screen distance about `(N − 1)` strides of the picture's stride (`rig.stride` for `'front'`, or leg length × .42 for `'side'`); a much longer or shorter path makes the feet glide on the floor. Add the footstep sounds at `phase = 1, 2, … N` (the landings).
- Pace: a step every 0.45–0.6 s looks natural at 30 fps; faster than 0.35 s looks like running on the spot.

| `view` | for | what you see |
|---|---|---|
| `'front'` | walking toward or away from the camera (and across it, when the figure keeps facing us) | the lifted knee comes up, the shin foreshortens and the foot tilts; the foot lands lower on screen (nearer the camera) |
| `'side'` + `dir: 1 \| -1` | crossing the frame to the right / left | the knee bends toward `dir`, the foot swings forward through the air (two-bone IK); best on figures with loose trousers; edges at the knee are rougher on tight ones |

Options of `walk(phase, N, first = 'L')`: `first: 'R'` starts with the other leg. `w.L` and `w.R` hold `{o, lift, swing}` for each leg (foot offset from the hips in strides, knee-lift 0…1).

## Approved settings (CAS Consulting reference)

These are the defaults in `legwalk.js`, approved on stills and clips of a casual 3D figure (1024×1536 picture, `hipY` 830, leg length about 590 px).

| | `view: 'front'` (toward the camera) | `view: 'side'` (across the frame, `dir: -1` for leftward) |
|---|---|---|
| leg lift | **17 %** of the leg length (`.173502`) | **8 %** of the leg length (`.08`) |
| stride | 13 % of the leg length (foot lands lower on screen) | 42 % of the leg length (foot swings forward) |
| knee | opens sideways 14 px at the top of the lift; the thigh rises 70 % of the foot's lift | bends toward `dir` by two-bone IK; foot tilts up to .38 rad when lifted |
| used in a film | the park: 7 steps in 3.5 s (a step every 0.5 s), figure grows from scale .2 to .68 | the café: 6 steps in 3.0 s (a step every 0.5 s), 390 px across the frame |
| body | `hop = 7 px * w.bob`, `lean = .02 rad * w.sway` | the same |

Lift history, for anyone who wants a livelier walk: the first version used 42 % (front) and 24 % (side); the approved values are the result of several rounds of reducing it (front 17 %, side 8 %). Raise `rig.lift` (pixels) in the rig to override.

## Rigging a character (about two minutes)

`LegWalk.rig(img, overrides)` estimates the joints from the picture's alpha (feet at the bottom, centre line between the feet). Look at one still and give what it gets wrong, in source-image pixels:

| field | meaning | typical |
|---|---|---|
| `hipY` | where the legs begin (the crotch / the top of the inseam) | about 47 % of the figure's height above the soles; **set it by eye** |
| `kneeY`, `ankleY` | knee and ankle rows | halfway; 7 % of the height above the soles |
| `coverY` | rows above it never move and hide the hip joint | `hipY + 44`; for a **long coat or skirt**, its hem (the legs then move under it, only the calves show) |
| `cx` | centre line between the legs | estimated |
| `left` | `'left'` if the character's left leg is on the picture's left (a figure seen from behind) | default: on the right (facing us) |
| `stride`, `lift`, `kneeOut` | pixel size of a stride, the foot's lift (default 17 % of the leg length for `'front'`, 8 % for `'side'`: a low, relaxed step), how far the knee opens sideways | from the leg length |

Check the result with a contact sheet of stills at `phase` .5, 1.5 and 2.5 (`core/render/still.mjs`). The seams at hip, knee and ankle should not show; if one does, move that row a few pixels.

## Limits (say so to the client)

- It moves **legs only**. Arms, hands in pockets and the head stay as drawn (the film's `person()` adds breathing, sway and a head tilt on top). A figure whose legs are hidden by a floor-length gown or robe cannot take a leg step: give it a gentle sway and a hem swing instead.
- It bends the picture; it does not know what is behind a leg. A step that crosses the other leg, or a very large stride, shows the cut. Keep strides modest (the defaults are).
- The character's own picture is the client's: the skill adds no art.
