// Primary provider: Sarvam realtime streaming through our server.
import TranscriptionProvider from './TranscriptionProvider.js';

// The query tells the server who is recording, so it can start feedback the moment she stops.
const defaultSocket = (query = {}) => {
  const params = new URLSearchParams(Object.entries(query).filter(([, v]) => v));
  return new WebSocket(`${window.location.protocol === 'https:' ? 'wss' : 'ws'}://${window.location.host}/stream${params.size ? `?${params}` : ''}`);
};

export default class SarvamProvider extends TranscriptionProvider {
  constructor(options = {}) {
    super('sarvam', options);
    this.openSocket = options.openSocket ?? (() => defaultSocket(options.query));
    this.streamId = null;
    this.segments = []; // indexed by Sarvam's utterance number
    this.queue = [];
    this.ended = false;
    this.done = new Promise((resolve) => { this.finish = resolve; });
  }

  start() {
    this.startedAt = Date.now();
    this.socket = this.openSocket();
    this.socket.binaryType = 'arraybuffer';
    this.socket.onopen = () => {
      this.queue.splice(0).forEach((m) => this.socket.send(m));
    };
    this.socket.onmessage = (event) => this.handle(JSON.parse(event.data));
    this.socket.onerror = () => this.fail('connection error');
    this.socket.onclose = () => {
      if (!this.ended) this.fail('connection closed early');
      this.finish();
    };
    // No session means no key, no network or no server.
    this.connectTimer = setTimeout(() => this.fail('no session within 8s'), 8000);
  }

  send(message) {
    if (this.socket.readyState === 1) this.socket.send(message);
    else if (this.socket.readyState === 0) this.queue.push(message);
  }

  sendAudio(chunk) {
    if (!this.failed) this.send(chunk);
  }

  handle(message) {
    const { event, utterance_idx: index, text } = message;
    if (event === 'didi.stream') {
      this.streamId = message.stream_id;
    } else if (event === 'session.begin') {
      clearTimeout(this.connectTimer);
      this.log(`sarvam session open after ${Date.now() - this.startedAt}ms`);
    } else if (event === 'transcript.partial' || event === 'transcript.final') {
      const final = event === 'transcript.final';
      if (!this.sawText) {
        this.sawText = true;
        this.log(`sarvam first words after ${Date.now() - this.startedAt}ms`);
      }
      if (!final && this.segments[index]?.final) return;
      const startMs = message.start_s === undefined ? null : Math.round(message.start_s * 1000);
      const endMs = message.end_s === undefined ? null : Math.round(message.end_s * 1000);
      this.segments[index] = { text, startMs, endMs, language: message.language, words: [], final };
      (final ? this.finalListener : this.partialListener)(this.current());
    } else if (event === 'error') {
      this.log(`sarvam error: ${message.code ?? ''} ${message.message}`);
      if (message.is_fatal) this.fail(message.message);
    } else if (event === 'session.end') {
      this.ended = true;
      this.finish();
    }
  }

  current() {
    return this.segments.filter(Boolean);
  }

  async stop() {
    const stoppedAt = Date.now();
    clearTimeout(this.connectTimer);
    if (!this.failed) {
      this.send(JSON.stringify({ event: 'end' }));
      let timer;
      await Promise.race([this.done, new Promise((resolve) => { timer = setTimeout(resolve, 4000); })]);
      clearTimeout(timer);
      this.ended = true;
      // Words still unconfirmed here are kept as they are.
      this.log(`sarvam finalised in ${Date.now() - stoppedAt}ms`);
    }
    this.close();
    return this.current();
  }

  close() {
    clearTimeout(this.connectTimer);
    this.ended = true;
    this.socket?.close();
  }

  abort() { this.close(); }
}
