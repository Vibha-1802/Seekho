// Secondary provider: Whisper on rolling chunks. Each chunk is 4s of new audio
// plus 1s already heard. Word timestamps decide where two chunks join.
import TranscriptionProvider from './TranscriptionProvider.js';
import { postAudio } from './api.js';
import { joinPcm, pcmToWav, SAMPLE_RATE } from '../audio/wav.js';

const STEP = 4 * SAMPLE_RATE;
const OVERLAP = SAMPLE_RATE;
const toMs = (samples) => Math.round((samples / SAMPLE_RATE) * 1000);

// Whisper invents words for silent audio, so quiet chunks are not sent.
const isQuiet = (pcm) => !pcm.some((s) => Math.abs(s) > 500);

/**
 * Keep the new chunk's words from the middle of its overlap onwards.
 * Words before that point come from the earlier chunk.
 */
export function mergeWords(previous, incoming, cutMs) {
  const middle = (w) => (w.startMs + w.endMs) / 2;
  return [...previous.filter((w) => middle(w) < cutMs), ...incoming.filter((w) => middle(w) >= cutMs)];
}

export default class WhisperProvider extends TranscriptionProvider {
  constructor(options = {}) {
    super('whisper', options);
    this.transcribe = options.transcribe ?? ((wav) => postAudio('whisper', wav));
    this.chunks = [];
    this.total = 0;
    this.sent = 0; // samples already covered by a request
    this.words = [];
    this.work = Promise.resolve();
  }

  start() {
    this.startedAt = Date.now();
  }

  sendAudio(chunk) {
    if (this.failed) return;
    this.chunks.push(chunk);
    this.total += chunk.length;
    while (this.total - this.sent >= STEP) this.queue(this.sent + STEP, false);
  }

  queue(end, last) {
    const start = Math.max(0, this.sent - OVERLAP);
    const from = this.sent;
    this.sent = end;
    this.work = this.work.then(() => this.run(start, from, end, last));
  }

  async run(start, from, end, last) {
    if (this.failed) return;
    const pcm = joinPcm(this.chunks).subarray(start, end);
    if (isQuiet(pcm.subarray(from - start))) return;
    const sentAt = Date.now();
    try {
      const result = await this.transcribe(pcmToWav(pcm));
      this.log(`whisper chunk ${toMs(start)}-${toMs(end)}ms took ${Date.now() - sentAt}ms`);
      const offset = toMs(start);
      let words = result.words.map((w) => ({ ...w, startMs: w.startMs + offset, endMs: w.endMs + offset }));
      // A model without timestamps cannot be trimmed, so its text is taken per chunk.
      if (!words.length && result.text) words = [{ word: result.text, startMs: toMs(from), endMs: toMs(end) }];
      const cutMs = start === 0 ? 0 : toMs((start + from) / 2);
      this.words = mergeWords(this.words, words, cutMs);
      // Words inside the next overlap may still change.
      const firmUntil = last ? Infinity : toMs(end - OVERLAP / 2);
      const segments = this.segmentsUpTo(firmUntil);
      (segments.some((s) => !s.final) ? this.partialListener : this.finalListener)(segments);
    } catch (error) {
      this.fail(error.message);
    }
  }

  segmentsUpTo(firmUntil) {
    const make = (words, final) => words.length && {
      text: words.map((w) => w.word.trim()).join(' '),
      startMs: words[0].startMs,
      endMs: words.at(-1).endMs,
      words,
      final,
    };
    const firm = this.words.filter((w) => w.endMs <= firmUntil);
    return [make(firm, true), make(this.words.slice(firm.length), false)].filter(Boolean);
  }

  async stop() {
    const stoppedAt = Date.now();
    if (!this.failed && this.total > this.sent) this.queue(this.total, true);
    await this.work;
    this.log(`whisper finalised in ${Date.now() - stoppedAt}ms`);
    return this.segmentsUpTo(Infinity);
  }

  abort() { this.failed = true; }
}
