// Microphone capture: PCM chunks for transcription, MediaRecorder for the full
// recording, and an analyser for the waveform. Everything stays in memory.
import { SAMPLE_RATE } from './wav.js';

export const MAX_SECONDS = 30;

export const microphoneSupported = () =>
  Boolean(navigator.mediaDevices?.getUserMedia && window.MediaRecorder && window.AudioWorkletNode);

export async function createRecorder({ onChunk, onLimit }) {
  const stream = await navigator.mediaDevices.getUserMedia({
    audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true },
  });
  const context = new AudioContext();
  const release = () => {
    stream.getTracks().forEach((t) => t.stop());
    if (context.state !== 'closed') context.close();
  };

  try {
    await context.audioWorklet.addModule(`${import.meta.env.BASE_URL}pcm-worklet.js`);
    const source = context.createMediaStreamSource(stream);
    const analyser = context.createAnalyser();
    analyser.fftSize = 256;
    const worklet = new AudioWorkletNode(context, 'pcm-worklet');
    source.connect(analyser);
    source.connect(worklet);
    worklet.connect(context.destination); // it outputs silence, but must be connected to run

    const media = new MediaRecorder(stream);
    const parts = [];
    media.ondataavailable = (e) => e.data.size && parts.push(e.data);

    let samples = 0;
    let stopping = null;
    worklet.port.onmessage = ({ data }) => {
      const room = MAX_SECONDS * SAMPLE_RATE - samples;
      if (room <= 0) return;
      const chunk = data.length > room ? data.slice(0, room) : data;
      samples += chunk.length;
      onChunk(chunk, samples);
      if (samples >= MAX_SECONDS * SAMPLE_RATE) onLimit();
    };

    await context.resume();
    media.start(1000);
    // In case the audio clock stalls.
    const backup = setTimeout(onLimit, (MAX_SECONDS + 2) * 1000);

    return {
      analyser,
      stop() {
        stopping ??= new Promise((resolve) => {
          clearTimeout(backup);
          worklet.port.onmessage = null;
          const done = () => {
            release();
            resolve({ blob: new Blob(parts, { type: media.mimeType }), samples });
          };
          if (media.state === 'inactive') return done();
          media.onstop = done;
          return media.stop();
        });
        return stopping;
      },
    };
  } catch (error) {
    release();
    throw error;
  }
}
