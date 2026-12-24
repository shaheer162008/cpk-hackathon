/** Two soft notes. Browsers allow sound only after the first click on the page. */
export function chime(): void {
  if (!navigator.userActivation?.hasBeenActive) return;
  const audio = new AudioContext();
  [659, 880].forEach((pitch, i) => {
    const note = audio.createOscillator();
    const volume = audio.createGain();
    const start = audio.currentTime + i * 0.18;
    note.type = "sine";
    note.frequency.value = pitch;
    volume.gain.setValueAtTime(0, start);
    volume.gain.linearRampToValueAtTime(0.14, start + 0.03);
    volume.gain.exponentialRampToValueAtTime(0.001, start + 0.6);
    note.connect(volume).connect(audio.destination);
    note.start(start);
    note.stop(start + 0.6);
    if (i === 1) note.onended = () => void audio.close();
  });
}
