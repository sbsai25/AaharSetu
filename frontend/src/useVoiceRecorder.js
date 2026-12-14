import { useEffect, useRef, useState } from 'react';

const pauseToSubmit = 1150;
const timeToSpeak = 12000;
const maxHandsFreeTurn = 35000;
const energyInterval = 40;

export function useVoiceRecorder({ onClip, onError }) {
  const [mode, setMode] = useState('idle');
  const active = useRef(null);

  function dispose(session) {
    if (!session) return;
    window.clearTimeout(session.limit);
    window.clearInterval(session.monitor);
    session.stream?.getTracks().forEach(track => track.stop());
    if (session.context && session.context.state !== 'closed') session.context.close().catch(() => {});
    if (active.current === session) active.current = null;
  }

  function stop() {
    const session = active.current;
    if (session?.recorder?.state === 'recording') {
      window.clearInterval(session.monitor);
      setMode('stopping');
      session.recorder.stop();
    }
  }

  function cancel() {
    const session = active.current;
    if (session) {
      session.discard = true;
      if (session.recorder?.state === 'recording') session.recorder.stop();
      dispose(session);
    }
    setMode('idle');
  }

  useEffect(() => () => {
    const session = active.current;
    if (session) session.discard = true;
    if (session?.recorder?.state === 'recording') session.recorder.stop();
    dispose(session);
  }, []);

  function watchForPause(session) {
    const source = session.context.createMediaStreamSource(session.stream);
    const analyser = session.context.createAnalyser();
    analyser.fftSize = 1024;
    source.connect(analyser);
    const samples = new Float32Array(analyser.fftSize);
    const startTime = performance.now();
    let activeSpeech = 0;
    let lastSpeech = startTime;
    let noiseFloor = 0.006;

    session.monitor = window.setInterval(() => {
      const now = performance.now();
      analyser.getFloatTimeDomainData(samples);
      let energy = 0;
      for (const value of samples) energy += value * value;
      const rms = Math.sqrt(energy / samples.length);

      if (rms > Math.max(0.014, noiseFloor * 2.6)) {
        activeSpeech += energyInterval;
        lastSpeech = now;
      } else {
        noiseFloor = noiseFloor * 0.95 + rms * 0.05;
      }

      if (activeSpeech >= 200 && (now - lastSpeech >= pauseToSubmit || now - startTime >= maxHandsFreeTurn)) {
        stop();
      } else if (activeSpeech < 200 && now - startTime >= timeToSpeak) {
        cancel();
        onError('I did not hear enough speech. Start again or type your answer.');
      }
    }, energyInterval);
  }

  async function start({ automatic = false } = {}) {
    if (active.current) return;
    if (!navigator.mediaDevices?.getUserMedia || !window.MediaRecorder) {
      onError('Microphone access needs HTTPS or localhost. Upload a clip or type your recipe.');
      return;
    }
    const AudioContext = window.AudioContext || window.webkitAudioContext;
    if (automatic && !AudioContext) {
      onError('Hands-free recording is unavailable in this browser. Use Record recipe or type instead.');
      return;
    }

    const session = { discard: false, automatic };
    active.current = session;
    setMode('starting');
    try {
      if (automatic) {
        session.context = new AudioContext();
        session.resumed = session.context.resume().then(() => true, () => false);
      }
      session.stream = await navigator.mediaDevices.getUserMedia({
        audio: { echoCancellation: true, noiseSuppression: true },
      });
      if (session.discard) {
        dispose(session);
        return;
      }

      const recorder = new MediaRecorder(session.stream);
      session.recorder = recorder;
      const chunks = [];
      recorder.ondataavailable = event => {
        if (event.data.size) chunks.push(event.data);
      };
      recorder.onerror = () => {
        session.discard = true;
        dispose(session);
        setMode('idle');
        onError('Recording stopped unexpectedly. Try the microphone again, upload a clip, or type.');
      };
      recorder.onstop = () => {
        dispose(session);
        if (session.discard) return;
        setMode('idle');
        const type = recorder.mimeType || chunks[0]?.type || 'audio/webm';
        const extension = type.includes('mp4') ? 'm4a' : type.includes('ogg') ? 'ogg' : type.includes('wav') ? 'wav' : 'webm';
        const clip = new File(chunks, `recipe.${extension}`, { type });
        if (clip.size) onClip(clip, session.automatic);
        else onError('No audio was captured. Please try again.');
      };
      if (automatic) {
        let audioReady;
        try {
          audioReady = await Promise.race([
            session.resumed, new Promise(resolve => { session.limit = window.setTimeout(() => resolve(false), 1500); }),
          ]);
        } finally {
          window.clearTimeout(session.limit);
        }
        if (session.discard) return;
        if (!audioReady) throw new Error('Audio input monitoring did not start.');
      }

      recorder.start();
      setMode('recording');
      if (automatic) watchForPause(session);
      else session.limit = window.setTimeout(stop, 60000);
    } catch (error) {
      dispose(session);
      if (session.discard) return;
      setMode('idle');
      onError(error.name === 'NotAllowedError'
        ? 'Microphone permission was denied. You can upload a clip or type instead.'
        : 'The microphone could not start. You can upload a clip or type instead.');
    }
  }

  return { mode, start, stop, cancel };
}
