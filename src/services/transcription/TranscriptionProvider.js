/**
 * Interface for live transcription.
 *
 *   start()          begin a session
 *   sendAudio(chunk) Int16Array, 16kHz mono
 *   onPartial(cb)    cb(segments) with words that may still change
 *   onFinal(cb)      cb(segments) each time more text is confirmed
 *   stop()           resolves with the final segments
 *   abort()          drop the session without a result
 *
 * A segment is { text, startMs, endMs, language?, words, final }.
 */
export default class TranscriptionProvider {
  constructor(name, { log = () => {}, onError = () => {} } = {}) {
    this.name = name;
    this.log = log;
    this.reportError = onError;
    this.failed = false;
    this.partialListener = () => {};
    this.finalListener = () => {};
  }

  onPartial(cb) { this.partialListener = cb; }

  onFinal(cb) { this.finalListener = cb; }

  fail(message) {
    if (this.failed) return;
    this.failed = true;
    this.log(`${this.name} failed: ${message}`);
    this.reportError(this, message);
  }

  start() { throw new Error('start() not implemented'); }

  sendAudio() { throw new Error('sendAudio() not implemented'); }

  stop() { throw new Error('stop() not implemented'); }

  abort() {}
}
