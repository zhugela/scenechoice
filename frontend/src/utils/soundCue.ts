const STORAGE_KEY = "sc-sound-enabled";

export function readSoundEnabled(): boolean {
  try {
    return localStorage.getItem(STORAGE_KEY) === "true";
  } catch {
    return false;
  }
}

export function saveSoundEnabled(enabled: boolean): void {
  try {
    localStorage.setItem(STORAGE_KEY, String(enabled));
  } catch {
    // 受限浏览器保持静默即可。
  }
}

export function playSoundCue(kind: "choice" | "scene" | "ending" | "intertitle", enabled: boolean): void {
  if (!enabled || typeof window === "undefined") return;
  try {
    const AudioContextCtor = window.AudioContext ?? (window as Window & { webkitAudioContext?: typeof AudioContext }).webkitAudioContext;
    if (!AudioContextCtor) return;
    const context = new AudioContextCtor();
    const oscillator = context.createOscillator();
    const gain = context.createGain();
    const base = kind === "ending" ? 440 : kind === "intertitle" ? 180 : kind === "scene" ? 330 : 260;
    oscillator.frequency.value = base;
    oscillator.type = "sine";
    gain.gain.setValueAtTime(0.0001, context.currentTime);
    gain.gain.exponentialRampToValueAtTime(0.035, context.currentTime + 0.02);
    gain.gain.exponentialRampToValueAtTime(0.0001, context.currentTime + 0.18);
    oscillator.connect(gain).connect(context.destination);
    oscillator.start();
    oscillator.stop(context.currentTime + 0.2);
    oscillator.addEventListener("ended", () => { void context.close(); }, { once: true });
  } catch {
    // Web Audio 不可用时保持无声降级。
  }
}
