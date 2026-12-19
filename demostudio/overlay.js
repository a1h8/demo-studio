// Overlay injected into every page during rendering: cursor, highlight box,
// subtitles, "synthetic voice" notice and an avatar whose mouth follows the audio.
// __AVATAR_SVG__ and __OPTS__ are substituted by demostudio/render.py.
(() => {
  if (window.__demo) return;
  const AVATAR = __AVATAR_SVG__;
  const OPTS = __OPTS__;
  const st = { env: null, fps: 30, t0: 0, open: 0, blinkT: -1, nextBlink: 0, ready: false };
  let root, cur, ring, hl, sub, av, q = {};

  const css = `
  #dsov{position:fixed;inset:0;pointer-events:none;z-index:2147483647;font:500 20px/1.35 "Segoe UI",system-ui,sans-serif}
  #dsov .cur{position:absolute;left:0;top:0;width:26px;height:26px;transform:translate(-3px,-2px);filter:drop-shadow(0 2px 3px rgba(0,0,0,.35))}
  #dsov .ring{position:absolute;width:44px;height:44px;margin:-22px 0 0 -22px;border-radius:50%;border:3px solid #e0115f;opacity:0}
  #dsov .ring.on{animation:dsring .55s ease-out}
  @keyframes dsring{from{opacity:1;transform:scale(.3)}to{opacity:0;transform:scale(1.4)}}
  #dsov .hl{position:absolute;border:3px solid #e0115f;border-radius:8px;box-shadow:0 0 0 9999px rgba(8,18,45,.38);opacity:0;transition:all .35s ease}
  #dsov .sub{position:absolute;left:50%;bottom:28px;transform:translateX(-50%);max-width:min(72%,1000px);background:rgba(11,31,75,.9);color:#fff;padding:10px 18px;border-radius:10px;text-align:center;opacity:0;transition:opacity .25s}
  #dsov .sub.on{opacity:1}
  #dsov .notice{position:absolute;left:14px;bottom:14px;background:rgba(11,31,75,.78);color:#fff;font-size:13px;padding:4px 10px;border-radius:999px}
  #dsov .av{position:absolute;right:22px;bottom:22px;width:${OPTS.avatarSize}px;height:${Math.round(OPTS.avatarSize * 1.3)}px;border-radius:18px;overflow:hidden;background:#dcebe6;box-shadow:0 6px 24px rgba(0,0,0,.28);border:3px solid #fff}
  #dsov .av svg{width:100%;height:100%;display:block}`;

  function build() {
    if (root || !document.documentElement) return;
    const style = document.createElement('style'); style.textContent = css;
    root = document.createElement('div'); root.id = 'dsov';
    root.innerHTML = `<svg class="cur" viewBox="0 0 24 24"><path d="M3 2l7 19 2.6-7.4L20 11z" fill="#fff" stroke="#111" stroke-width="1.6" stroke-linejoin="round"/></svg><div class="ring"></div><div class="hl"></div><div class="sub"></div>`
      + (OPTS.notice ? `<div class="notice"></div>` : '')
      + (OPTS.avatar ? `<div class="av">${AVATAR}</div>` : '');
    (document.body || document.documentElement).append(style, root);
    cur = root.querySelector('.cur'); ring = root.querySelector('.ring'); hl = root.querySelector('.hl'); sub = root.querySelector('.sub');
    if (OPTS.notice) root.querySelector('.notice').textContent = OPTS.notice;
    if (OPTS.avatar) for (const id of ['headG', 'lidL', 'lidR', 'lashL', 'lashR', 'mF', 'mClip', 'mT', 'mTo', 'mL', 'mU', 'dL', 'dR'])
      q[id] = document.getElementById('dsav-' + id);
    q.ok = ['headG', 'lidL', 'lidR', 'lashL', 'lashR', 'mF', 'mClip', 'mT', 'mTo', 'mL', 'mU', 'dL', 'dR'].every(id => q[id]);
    let p = { x: innerWidth * .5, y: innerHeight * .45 };
    try { p = JSON.parse(sessionStorage.getItem('__dscur')) || p } catch {}
    place(p.x, p.y);
    st.ready = true; requestAnimationFrame(loop);
  }
  if (document.body) build(); else document.addEventListener('DOMContentLoaded', build);

  function place(x, y) { cur.style.left = x + 'px'; cur.style.top = y + 'px'; cur._x = x; cur._y = y; try { sessionStorage.setItem('__dscur', JSON.stringify({ x, y })) } catch {} }

  const f1 = n => n.toFixed(1);
  function mouth(open, smile) {
    const cx = 200, w = 27, cy = 278 - smile * 4, L = f1(cx - w), R = f1(cx + w);
    const u = 1 + smile * 5, lo = 4 + open * 40, yb = f1(cy + u + lo), yl = f1(cy + u + lo + 8);
    const up = `M${L} ${f1(cy)}C${f1(cx - w * .5)} ${f1(cy + u)} ${f1(cx + w * .5)} ${f1(cy + u)} ${R} ${f1(cy)}`;
    const outer = `${up}C${f1(cx + w * .55)} ${yb} ${f1(cx - w * .55)} ${yb} ${L} ${f1(cy)}Z`;
    q.mF.setAttribute('d', outer); q.mClip.setAttribute('d', outer);
    q.mL.setAttribute('d', `M${R} ${f1(cy)}C${f1(cx + w * .55)} ${yb} ${f1(cx - w * .55)} ${yb} ${L} ${f1(cy)}C${f1(cx - w * .5)} ${yl} ${f1(cx + w * .5)} ${yl} ${R} ${f1(cy)}Z`);
    q.mT.setAttribute('d', up); q.mT.setAttribute('stroke-width', f1(2 * Math.min(7, 2 + lo * .32)));
    q.mTo.setAttribute('cy', f1(cy + u * .75 + lo * .75 - 2)); q.mTo.setAttribute('rx', f1(w * .45)); q.mTo.setAttribute('opacity', open > .35 ? '1' : '0');
    q.mU.setAttribute('d', `${up}M${L} ${f1(cy)}C${f1(cx - w * .5)} ${yl} ${f1(cx + w * .5)} ${yl} ${R} ${f1(cy)}`);
    const d = s => { const x = cx + s * (w + 2); return `M${f1(x - s)} ${f1(cy - 6)}Q${f1(x + s * 4)} ${f1(cy - 1)} ${f1(x + s)} ${f1(cy + 4)}` };
    q.dL.setAttribute('d', d(-1)); q.dR.setAttribute('d', d(1));
  }

  function loop(t) {
    if (OPTS.avatar && q.ok) {
      let target = .22; // resting smile, teeth visible
      if (st.env) {
        const i = Math.floor((t - st.t0) / 1000 * st.fps);
        if (i >= 0 && i < st.env.length) target = .1 + st.env[i] * .95; else if (i >= st.env.length) st.env = null;
      }
      st.open += (target - st.open) * .45;
      if (t > st.nextBlink) { st.blinkT = t; st.nextBlink = t + 1800 + Math.random() * 4000 }
      let blink = 0; if (st.blinkT > 0) { const u = (t - st.blinkT) / 160; blink = u < 1 ? Math.sin(u * Math.PI) : 0; if (u >= 1) st.blinkT = -1 }
      const H = 12 + 26 * blink;
      for (const [l, s] of [[q.lidL, q.lashL], [q.lidR, q.lashR]]) { l.setAttribute('height', f1(H)); s.setAttribute('transform', `translate(0 ${f1(H - 16)})`) }
      const talk = st.env ? Math.sin(t / 1000 * 7) * 2 : 0;
      q.headG.setAttribute('transform', `translate(${f1(Math.sin(t / 2300) * 2)} ${f1(talk + Math.sin(t / 1000 * 1.6) * 1.2)})`);
      mouth(st.open, 1);
    }
    requestAnimationFrame(loop);
  }

  const wait = ms => new Promise(r => setTimeout(r, ms));
  window.__demo = {
    ready: () => st.ready,
    subtitle(text) { if (!sub) return; sub.textContent = text || ''; sub.classList.toggle('on', !!text && OPTS.subtitles) },
    speak(env, fps, offsetMs = 0) { st.env = env; st.fps = fps; st.t0 = performance.now() - offsetMs },
    silence() { st.env = null },
    async moveTo(x, y, ms = 600) {
      const x0 = cur._x, y0 = cur._y, t0 = performance.now();
      for (;;) {
        const k = Math.min(1, (performance.now() - t0) / ms), e = k < .5 ? 2 * k * k : 1 - (-2 * k + 2) ** 2 / 2;
        place(x0 + (x - x0) * e, y0 + (y - y0) * e);
        if (k >= 1) break; await wait(16);
      }
    },
    click(x, y) { ring.style.left = x + 'px'; ring.style.top = y + 'px'; ring.classList.remove('on'); void ring.offsetWidth; ring.classList.add('on') },
    highlight(r) {
      if (!r) { hl.style.opacity = 0; return }
      const m = 6; Object.assign(hl.style, { left: r.x - m + 'px', top: r.y - m + 'px', width: r.width + 2 * m + 'px', height: r.height + 2 * m + 'px', opacity: 1 });
    },
  };
})();
