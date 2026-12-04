// Microphone with voice-activity detection (ported from static/chat.js).
//
// iPhone notes: while a page holds the microphone, iOS routes sound to the quiet earpiece, and after audio playback
// it may suspend the AudioContext. So the microphone is opened per recording and released right after it (except in
// hands-free mode), the AudioContext is resumed before listening, and if the level meter stays silent the recording
// is not cut short: it runs until the resident taps stop (or the time limit) and is sent as is.

type AudioSessionNav = Navigator & { audioSession?: { type: string } };
const setAudioSession = (type: string) => { try { const s = (navigator as AudioSessionNav).audioSession; if (s) s.type = type; } catch { /* */ } };

export interface RecordOptions { maxSeconds?: number; silenceMs?: number; threshold?: number; onLevel?: (level: number) => void }

export class MicRecorder {
  stream: MediaStream | null = null;
  private ctx: AudioContext | null = null;
  private rec: MediaRecorder | null = null;
  private raf = 0;
  private timer = 0;

  static supported() { return typeof navigator.mediaDevices?.getUserMedia === 'function' && !!window.MediaRecorder; }

  async open() {
    if (this.stream && this.stream.getAudioTracks().some((t) => t.readyState === 'live')) {
      // back from the background: the same microphone (no new permission prompt), its audio context resumed
      if (this.ctx && this.ctx.state === 'suspended') await this.ctx.resume().catch(() => {});
      return;
    }
    this.close();
    setAudioSession('play-and-record');
    this.stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true } });
    const AC = window.AudioContext || (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
    this.ctx = new AC();
  }
  close() {
    cancelAnimationFrame(this.raf);
    if (this.rec?.state === 'recording') { try { this.rec.stop(); } catch { /* */ } }
    this.stream?.getTracks().forEach((t) => t.stop());
    this.ctx?.close().catch(() => {});
    this.stream = null; this.ctx = null; this.rec = null;
    setAudioSession('playback');   // back to the loudspeaker
  }
  private analyser() {
    const an = this.ctx!.createAnalyser(); an.fftSize = 1024; this.ctx!.createMediaStreamSource(this.stream!).connect(an); return an;
  }
  private rms(an: AnalyserNode) {
    const b = new Float32Array(an.fftSize); an.getFloatTimeDomainData(b); let s = 0; for (const v of b) s += v * v; return Math.sqrt(s / b.length);
  }
  /** barge-in while an answer plays (hands-free): calls onSpeech once the voice holds above the threshold.
   *  Amigo's own voice must never count as the resident: getUserMedia keeps echoCancellation on, and on top of that
   *  the microphone must stay clearly above what the loudspeaker could leak into it. `playback()` is the RMS of what
   *  is playing right now (from the output analyser, or the server envelope); the echo ratio k (mic RMS per unit of
   *  playback RMS) is learned while the answer plays — it falls quickly to the lowest ratio seen and rises only
   *  slowly — and the voice must exceed max(threshold, 3·k·(loudest playback of the last 400 ms) + 0.01) for holdMs.
   *  The first 400 ms are ignored (the start of a sentence, while the echo canceller adapts). */
  watch(onSpeech: () => void, threshold = 0.06, holdMs = 350, playback?: () => number): () => void {
    if (!this.stream) return () => {};
    const an = this.analyser(); let since = 0, stopped = false;
    const t0 = performance.now();
    let k = 0.25;                                     // assume ≤ 25 % residual echo until measured
    const recent: { t: number; v: number }[] = [];
    const tick = () => {
      if (stopped) return;
      const now = performance.now(), lvl = this.rms(an), out = playback ? playback() : 0;
      recent.push({ t: now, v: out }); while (recent.length && now - recent[0].t > 400) recent.shift();
      const outMax = recent.reduce((m, r) => Math.max(m, r.v), 0);
      if (out > 0.02) { const ratio = lvl / out; k = ratio < k ? k * 0.9 + ratio * 0.1 : k * 0.998 + Math.min(ratio, 1) * 0.002; k = Math.min(1, Math.max(0.02, k)); }
      const need = Math.max(threshold, 3 * k * outMax + 0.01);
      this.lastGate = { mic: lvl, out, need, k };
      if (now - t0 > 400 && lvl > need) { since = since || now; if (now - since > holdMs) { stopped = true; onSpeech(); return; } }
      else since = 0;
      this.raf = requestAnimationFrame(tick);
    };
    tick();
    return () => { stopped = true; cancelAnimationFrame(this.raf); };
  }
  /** the last barge-in gate reading (diagnostics) */
  lastGate = { mic: 0, out: 0, need: 0, k: 0 };
  async record({ maxSeconds = 45, silenceMs = 1300, threshold = 0.02, onLevel }: RecordOptions = {}): Promise<Blob | null> {
    if (!this.stream || !this.ctx) return null;
    try { if (this.ctx.state !== 'running') await this.ctx.resume(); } catch { /* */ }
    const an = this.analyser();
    const mime = ['audio/webm;codecs=opus', 'audio/mp4', 'audio/ogg;codecs=opus'].find((m) => MediaRecorder.isTypeSupported?.(m)) || '';
    const rec = new MediaRecorder(this.stream, mime ? { mimeType: mime } : undefined);
    this.rec = rec;
    const chunks: Blob[] = []; let heard = false, quietSince = 0, maxLvl = 0; const t0 = performance.now();
    return new Promise((resolve) => {
      rec.ondataavailable = (e) => { if (e.data.size) chunks.push(e.data); };
      rec.onstop = () => {
        cancelAnimationFrame(this.raf); clearInterval(this.timer); onLevel?.(0);
        const meterDead = maxLvl < 0.002;            // no level readings at all (iOS): keep what was recorded
        const long = performance.now() - t0 > 900;
        resolve((heard || (meterDead && long)) && chunks.length ? new Blob(chunks, { type: rec.mimeType || mime || 'audio/mp4' }) : null);
      };
      rec.start(250);
      const tick = () => {
        if (rec.state !== 'recording') return;
        const lvl = this.rms(an); maxLvl = Math.max(maxLvl, lvl); onLevel?.(lvl);
        const now = performance.now();
        if (lvl > threshold) { heard = true; quietSince = 0; } else if (heard) quietSince = quietSince || now;
        const meterDead = maxLvl < 0.002 && now - t0 > 1500;
        if ((heard && quietSince && now - quietSince > silenceMs)
            || (!heard && !meterDead && now - t0 > 8000)
            || now - t0 > (meterDead ? Math.min(maxSeconds, 20) : maxSeconds) * 1000) { rec.stop(); return; }
      };
      // a timer, not animation frames: frames pause when the page is hidden or the screen dims
      this.timer = window.setInterval(tick, 60);
    });
  }
  finish() { if (this.rec?.state === 'recording') this.rec.stop(); }
  get recording() { return this.rec?.state === 'recording'; }
}
