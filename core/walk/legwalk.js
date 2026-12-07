/* LegWalk — a walking skill for any full-body character image (RGBA, standing, facing the camera).
 * Contributed by CAS Consulting (MIT, like the rest of the library).
 * One step after the other: the LEFT leg lifts (knee bends, foot rises), the foot lands one step ahead; then the RIGHT leg does the same.
 * The figure is cut into a static upper body and two legs (thigh · calf · foot, each a separate piece, softly blended at the joints).
 * It works on a still picture (3D render, painting, cut-out), needs no skeleton file, and draws to any canvas 2D context. Deterministic.
 *
 *   <script src="/core/walk/legwalk.js"></script>
 *   const rig = LegWalk.rig(img, { hipY: 820 });                    // once per character; auto-estimated, any field can be overridden
 *   const w = LegWalk.walk(phase, N);                                // phase 0..N = N steps; gives {k, f, p, L, R}; p = body progress 0..1
 *   const cv = LegWalk.render(img, rig, w, { view: 'front' });       // canvas with the character in that pose (same size as img)
 *   ctx.drawImage(cv, x, y);                                         // then move the whole figure by w.p yourself (the feet stay planted: see WALK.md)
 *
 * view 'front' : he walks toward / away from the camera (feet rise and land lower on screen, the leg foreshortens)
 * view 'side'  : he crosses the frame to the left or right (the foot swings sideways, the knee bends, two-bone IK); opt dir = +1 right, −1 left
 * Rig fields (pixels of the source image): cx (centre line between the legs), hipY, kneeY, ankleY, footY, coverY (rows above it stay still
 * and hide the hip joint; a long coat: its hem), legL/legR = [x0,x1] of each leg; left = 'right' means the character's left leg is on the
 * image's right half (a figure facing the camera, the default).
 */
(function (G) {
  const TAU = Math.PI * 2, ss = x => (x = Math.max(0, Math.min(1, x)), x * x * (3 - 2 * x));
  const mk = (w, h) => { const c = document.createElement('canvas'); c.width = Math.ceil(w); c.height = Math.ceil(h); return c; };

  function rig(img, o = {}) {
    const W = img.width, H = img.height, c = mk(W, H), g = c.getContext('2d'); g.drawImage(img, 0, 0);
    const d = g.getImageData(0, 0, W, H).data, row = y => { let a = W, b = -1; for (let x = 0; x < W; x++) if (d[(y * W + x) * 4 + 3] > 40) { if (x < a) a = x; b = x; } return [a, b]; };
    let top = 0, foot = H - 1; while (top < H && row(top)[1] < 0) top++; while (foot > 0 && row(foot)[1] < 0) foot--;
    const fr = row(foot - 40), r = { W, H, topY: top, footY: foot };
    r.cx = o.cx ?? (fr[0] + fr[1]) / 2; r.footY = o.footY ?? foot;
    const span = r.footY - top;
    r.hipY = o.hipY ?? Math.round(r.footY - .47 * span); r.ankleY = o.ankleY ?? Math.round(r.footY - .072 * span);
    r.kneeY = o.kneeY ?? Math.round((r.hipY + r.ankleY) / 2); r.coverY = o.coverY ?? r.hipY + 44;
        r.legL = o.legL ?? [Math.round(r.cx), W]; r.legR = o.legR ?? [0, Math.round(r.cx)];    // L = the right half of the picture (a figure that faces us)
    if (o.left === 'left') [r.legL, r.legR] = [r.legR, r.legL];
    r.stride = o.stride ?? null; r.lift = o.lift ?? null; r.kneeOut = o.kneeOut ?? 14; r.ov = o.ov ?? 26;
    r._pieces = null; return r;
  }

  // a source slice [x0,x1]×[y0,y1+ov] whose last `ov` rows fade out, so the next piece (drawn after it) blends in
  function slice(img, x0, x1, y0, y1, ov, fadeTop) {
    const c = mk(x1 - x0, y1 - y0 + ov), g = c.getContext('2d'); g.drawImage(img, x0, y0, x1 - x0, y1 - y0 + ov, 0, 0, x1 - x0, y1 - y0 + ov);
    g.globalCompositeOperation = 'destination-in'; const gr = g.createLinearGradient(0, y1 - y0, 0, y1 - y0 + ov); gr.addColorStop(0, '#000'); gr.addColorStop(1, 'rgba(0,0,0,0)');
    g.fillStyle = gr; g.fillRect(0, 0, c.width, c.height); return c;
  }
  function pieces(img, r) {
    if (r._pieces && r._img === img) return r._pieces; r._img = img;
    const mkLeg = ([x0, x1]) => ({ x0, x1, mid: (x0 + x1) / 2,
      th: slice(img, x0, x1, r.hipY, r.kneeY, r.ov), ca: slice(img, x0, x1, r.kneeY, r.ankleY, r.ov),
      ft: (() => { const c = mk(x1 - x0, r.footY - r.ankleY + 4), g = c.getContext('2d'); g.drawImage(img, x0, r.ankleY, x1 - x0, r.footY - r.ankleY + 4, 0, 0, x1 - x0, r.footY - r.ankleY + 4); return c; })() });
    // the leg's own centre line: the middle of the alpha in a row of the thigh, calf and foot
    const probe = (L, y) => { const c = mk(L.x1 - L.x0, 1), g = c.getContext('2d'); g.drawImage(img, L.x0, y, L.x1 - L.x0, 1, 0, 0, L.x1 - L.x0, 1); const d = g.getImageData(0, 0, c.width, 1).data; let a = -1, b = -1; for (let x = 0; x < c.width; x++) if (d[x * 4 + 3] > 40) { if (a < 0) a = x; b = x; } return a < 0 ? c.width / 2 : (a + b) / 2; };
    const P = { L: mkLeg(r.legL), R: mkLeg(r.legR) };
    for (const k of 'LR') { const l = P[k]; l.hx = l.x0 + probe(l, r.hipY + 20); l.kx = l.x0 + probe(l, r.kneeY); l.ax = l.x0 + probe(l, r.ankleY - 20); l.fx = l.x0 + probe(l, r.ankleY + 30);
    }
    // the still upper body, its lower edge fading into the legs
    const t = mk(r.W, r.coverY), g = t.getContext('2d'); g.drawImage(img, 0, 0, r.W, r.coverY, 0, 0, r.W, r.coverY);
    g.globalCompositeOperation = 'destination-in'; const gr = g.createLinearGradient(0, r.coverY - 40, 0, r.coverY); gr.addColorStop(0, '#000'); gr.addColorStop(1, 'rgba(0,0,0,0)'); g.fillStyle = gr; g.fillRect(0, 0, r.W, r.coverY);
    P.body = t; return (r._pieces = P);
  }

  // N steps, left first: phase 0..N (any smooth clock; a straight line in time gives an even walk, with no stop-and-go between steps).
  // The body travels D strides, a C1-smooth curve (it speeds up over the first step, runs at a steady pace, slows over the last); every foot is
  // planted at a fixed place in the world while it carries weight, so it never skates. Per leg: o = foot offset from the hips in strides
  // (negative behind, positive ahead), lift 0..1 = how high the knee/foot is raised. p = body travel 0..1; bob and sway are smooth body motion.
  function walk(phase, N, first = 'L') {
    phase = Math.max(0, Math.min(N, phase)); const k = Math.min(N - 1, Math.floor(phase)), f = phase >= N ? 1 : phase - k;
    const dist = x => N < 2 ? x : x <= 1 ? .5 * x * x : x >= N - 1 ? (N - 1) - .5 * (N - x) * (N - x) : x - .5;
    const D = dist(phase), other = first === 'L' ? 'R' : 'L';
    const land = i => i < 0 ? 0 : Math.min(i + 1, N - 1);                                   // world place where step i puts its foot down
    const sw = (k % 2 === 0) ? first : other, st = sw === first ? other : first, e = ss(f);
    const from = land(k - 2), to = land(k), plantedAt = land(k - 1);
    const out = { k, f, D, p: N > 1 ? D / (N - 1) : 0, moving: phase > 0 && phase < N,
      bob: (1 - Math.cos(2 * Math.PI * f)) / 2, sway: Math.sin(Math.PI * phase) * (first === 'L' ? 1 : -1),
      [sw]: { o: from + (to - from) * e - D, lift: Math.sin(Math.PI * f), swing: true }, [st]: { o: plantedAt - D, lift: 0, swing: false } };
    return out;
  }

  // draw a source slice (image coordinates (x0,y0)…) so that its axis P0→P1 (along the limb in the picture) lands on D0→D1: rotated, stretched along the limb only
  function place(g, sl, x0, y0, P0, P1, D0, D1) {
    const pl = Math.hypot(P1[0] - P0[0], P1[1] - P0[1]) || 1, e2 = [(P1[0] - P0[0]) / pl, (P1[1] - P0[1]) / pl], e1 = [e2[1], -e2[0]];
    const dl = Math.hypot(D1[0] - D0[0], D1[1] - D0[1]) || 1, d2 = [(D1[0] - D0[0]) / dl, (D1[1] - D0[1]) / dl], d1 = [d2[1], -d2[0]], s = dl / pl;
    const m00 = s * d2[0] * e2[0] + d1[0] * e1[0], m01 = s * d2[0] * e2[1] + d1[0] * e1[1], m10 = s * d2[1] * e2[0] + d1[1] * e1[0], m11 = s * d2[1] * e2[1] + d1[1] * e1[1];
    g.setTransform(m00, m10, m01, m11, D0[0] - (m00 * P0[0] + m01 * P0[1]), D0[1] - (m10 * P0[0] + m11 * P0[1])); g.drawImage(sl, x0, y0);
  }
  function ik(H, A, l1, l2, dir) {            // two-bone IK: the knee (distance l1 from the hip, l2 from the ankle) bends toward +x (dir 1) or −x (dir −1)
    const dx = A[0] - H[0], dy = A[1] - H[1], d = Math.min(Math.hypot(dx, dy), l1 + l2 - .5), base = Math.atan2(dy, dx);
    const a = Math.acos(Math.max(-1, Math.min(1, (l1 * l1 + d * d - l2 * l2) / (2 * l1 * d))));
    const K1 = [H[0] + l1 * Math.cos(base + a), H[1] + l1 * Math.sin(base + a)], K2 = [H[0] + l1 * Math.cos(base - a), H[1] + l1 * Math.sin(base - a)];
    return (K1[0] - K2[0]) * dir >= 0 ? K1 : K2;
  }

  function render(img, r, w, o = {}) {
    const P = pieces(img, r), view = o.view || 'front', dir = o.dir ?? 1, W = r.W, H = r.H;
    const c = o.canvas || mk(W, H), g = c.getContext('2d'); g.setTransform(1, 0, 0, 1, 0, 0); g.clearRect(0, 0, W, H);
    const l1 = r.kneeY - r.hipY, l2 = r.ankleY - r.kneeY, leg = l1 + l2;
    const strideF = r.stride ?? (view === 'front' ? .13 * leg : .42 * leg), liftPx = r.lift ?? (view === 'front' ? .173502 * leg : .08 * leg)   /* 49 %, then 10 % and 10 % lower than the first version (.42 / .24) */;
    const order = w.L.swing ? ['R', 'L'] : ['L', 'R'];                        // the swinging leg is drawn in front
    for (const key of order) {
      const L = P[key], q = w[key], o2 = q.o * strideF, lf = q.lift, out = L.mid >= r.cx ? 1 : -1;   // out: the side the knee opens to
      const Hh = [L.hx, r.hipY]; let K, A, toe = 0, fsy = 1;
      if (view === 'front') {
        const gy = o2;                                                         // forward = nearer the camera = lower on the screen (and away: the sign flips)
        K = [L.kx + out * r.kneeOut * lf, r.kneeY + gy * .5 - liftPx * .7 * lf]; A = [L.ax + out * r.kneeOut * .4 * lf, r.ankleY + gy - liftPx * lf];
        fsy = 1 - .22 * lf; toe = 0;
      } else {
        A = [L.ax + dir * o2, r.ankleY - liftPx * lf]; K = ik(Hh, A, l1, l2, dir); toe = dir * (-.38 * lf + .10 * (q.swing ? 0 : q.o * 2));
      }
            // foot: rigid, its ankle point placed on the ankle, tilted a little
      g.save(); g.setTransform(1, 0, 0, 1, 0, 0); g.translate(A[0], A[1]); g.rotate(toe); g.scale(1, fsy); g.translate(-L.ax, -r.ankleY); g.drawImage(L.ft, L.x0, r.ankleY); g.restore();
      g.save(); place(g, L.ca, L.x0, r.kneeY, [L.kx, r.kneeY], [L.ax, r.ankleY], K, A); g.restore();          // calf
      g.save(); place(g, L.th, L.x0, r.hipY, [L.hx, r.hipY], [L.kx, r.kneeY], Hh, K); g.restore();            // thigh
    }
    g.setTransform(1, 0, 0, 1, 0, 0); g.drawImage(P.body, 0, 0);
    return c;
  }
  G.LegWalk = { rig, walk, render, ss };
})(typeof window !== 'undefined' ? window : globalThis);
