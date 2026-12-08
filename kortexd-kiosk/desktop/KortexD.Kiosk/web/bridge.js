// KortexD Kiosk bridge — injected by the kiosk host into every page of the approved site (generic: any web app).
// It reports activity (touch, keys) so the host can end an idle visitor session, opens the hidden administrator mode
// (hold the top-left corner for 5 seconds), applies the preferred microphone / camera / speaker, reports the
// available devices (names only), and relays host messages to the page as `kortexd:<type>` DOM events.
// It never reads or sends page content.
(() => {
  if (window.__kortexdBridge || !window.chrome || !window.chrome.webview) return;
  window.__kortexdBridge = true;
  const post = (m) => { try { window.chrome.webview.postMessage(m); } catch (e) { /* host gone */ } };
  let cfg = {};

  // activity (throttled to one message a second)
  let last = 0;
  const activity = () => { const n = Date.now(); if (n - last > 1000) { last = n; post({ type: 'activity' }); } };
  for (const ev of ['pointerdown', 'keydown', 'touchstart', 'wheel']) addEventListener(ev, activity, { capture: true, passive: true });

  // exit key (configured per kiosk; default "x"): stops the kiosk — never while typing in a text field
  addEventListener('keydown', (e) => {
    const key = (cfg.exit_key || '').toLowerCase();
    if (!key || e.ctrlKey || e.altKey || e.metaKey || (e.key || '').toLowerCase() !== key) return;
    const t = e.target;
    const typing = t && (t.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(t.tagName || ''));
    if (!typing) post({ type: 'exit' });
  }, true);

  // hidden administrator entry: a 5-second hold in the top-left corner
  let hold = null;
  addEventListener('pointerdown', (e) => {
    if (e.clientX < 64 && e.clientY < 64) hold = setTimeout(() => post({ type: 'admin' }), 5000);
  }, true);
  for (const ev of ['pointerup', 'pointercancel', 'pointerleave']) addEventListener(ev, () => { clearTimeout(hold); hold = null; }, true);

  // host → page
  window.chrome.webview.addEventListener('message', (ev) => {
    const m = ev.data || {};
    if (m.type === 'config') {
      const changed = cfg.preferred_speaker !== m.preferred_speaker;
      cfg = m;
      if (changed) reroute();          // a headset connected or dropped: move the sound that is set up now
    }
    window.dispatchEvent(new CustomEvent('kortexd:' + m.type, { detail: m }));
  });

  // page → host (a page may report its own state; generic contract)
  window.kortexdKiosk = {
    session: (active) => post({ type: 'session', active: !!active }),
    presence: (present) => post({ type: 'presence', present: !!present }),
    ready: () => post({ type: 'ready' }),
  };

  // preferred devices: a device whose name contains the configured text
  const md = navigator.mediaDevices;
  const find = async (kind, want) => {
    if (!want || !md) return null;
    try { return (await md.enumerateDevices()).find((d) => d.kind === kind && d.label.toLowerCase().includes(want.toLowerCase())) || null; }
    catch (e) { return null; }
  };
  if (md && md.getUserMedia) {
    const original = md.getUserMedia.bind(md);
    md.getUserMedia = async (c) => {
      try {
        if (c && c.audio) {
          const d = await find('audioinput', cfg.preferred_microphone);
          if (d) c.audio = Object.assign(typeof c.audio === 'object' ? c.audio : {}, { deviceId: { exact: d.deviceId } });
        }
        if (c && c.video) {
          const d = await find('videoinput', cfg.preferred_camera);
          if (d) c.video = Object.assign(typeof c.video === 'object' ? c.video : {}, { deviceId: { exact: d.deviceId } });
        }
      } catch (e) { /* default devices */ }
      return original(c);
    };
  }
  // the speaker: media elements when they play, and Web Audio contexts (a page may route its sound through one, as
  // AMIGO does) when they are made; both again when the preferred speaker changes (a Bluetooth headset connects or drops)
  const sinkFor = async () => (cfg.preferred_speaker ? ((await find('audiooutput', cfg.preferred_speaker)) || {}).deviceId || '' : '');
  const media = new Set(); const contexts = new Set();
  const sink = async (target) => {
    if (!target.setSinkId) return;
    const id = await sinkFor();
    if (target.__kortexdSinkId === id) return;
    try { await target.setSinkId(id); target.__kortexdSinkId = id; } catch (e) { /* device gone: Windows default */ }
  };
  const reroute = () => { media.forEach((m) => { void sink(m); }); contexts.forEach((c) => { void sink(c); }); };
  const play = HTMLMediaElement.prototype.play;
  HTMLMediaElement.prototype.play = function (...args) {
    if (!this.setSinkId || (!cfg.preferred_speaker && !this.__kortexdSinkId)) return play.apply(this, args);
    media.add(this);
    return sink(this).catch(() => null).then(() => play.apply(this, args));
  };
  for (const name of ['AudioContext', 'webkitAudioContext']) {
    const Base = window[name];
    if (typeof Base !== 'function') continue;
    const Wrapped = class extends Base {
      constructor(...a) { super(...a); contexts.add(this); if (cfg.preferred_speaker) void sink(this); }
    };
    try { Object.defineProperty(window, name, { value: Wrapped, configurable: true, writable: true }); } catch (e) { /* leave it */ }
  }

  // device report: names only (empty names until the site has microphone/camera permission)
  const report = async () => {
    if (!md) return;
    try {
      const d = await md.enumerateDevices();
      const names = (k) => d.filter((x) => x.kind === k).map((x, i) => x.label || `${k} ${i + 1}`);
      post({ type: 'devices', cameras: names('videoinput'), microphones: names('audioinput'), speakers: names('audiooutput') });
    } catch (e) { /* not available */ }
  };
  addEventListener('load', () => { setTimeout(report, 3000); post({ type: 'loaded' }); });
  if (md && md.addEventListener) md.addEventListener('devicechange', report);
})();
