// Compares Sarvam only, Whisper only and reconciled against your own transcripts.
// Needs the Whisper service running and SARVAM_API_KEY. Sarvam calls cost money.
import { existsSync, readFileSync } from 'node:fs';
import { resolve, dirname } from 'node:path';
import { phraseSurvival, score, summarise } from '../eval/metrics.js';
import { createEngines } from '../server/engines.js';
import { transcribeRecording } from '../server/reconcile/pipeline.js';

if (existsSync('.env')) process.loadEnvFile('.env');
const file = resolve(process.argv[2] ?? 'eval/recordings/reference.json');
if (!existsSync(file)) {
  console.error(`No dataset at ${file}. Copy eval/reference.example.json there and add your recordings.`);
  process.exit(1);
}

const engines = createEngines(process.env, fetch);
const whisper = await engines.whisper();
if (!engines.sarvam || !whisper) {
  console.error('Both engines are needed: set SARVAM_API_KEY and run "npm run whisper".');
  process.exit(1);
}

const systems = { sarvam: [], whisper: [], reconciled: [] };
const phrases = { sarvam: [0, 0], whisper: [0, 0], reconciled: [0, 0] };
const times = { sarvam: [], whisper: [], reconciled: [] };

for (const item of JSON.parse(readFileSync(file, 'utf8'))) {
  if (!item.permission) {
    console.log(`Skipped ${item.audio}: "permission" is not true`);
    continue;
  }
  const result = await transcribeRecording(readFileSync(resolve(dirname(file), item.audio)), {
    engines: { sarvam: engines.sarvam, whisper },
  });
  if (!result.cross_verified) {
    console.log(`Skipped ${item.audio}: one engine failed`);
    continue;
  }
  const { providers, totalProcessingMs } = result.transcription_metadata;
  times.sarvam.push(providers.sarvam.processingMs);
  times.whisper.push(providers.whisper.processingMs);
  times.reconciled.push(totalProcessingMs);
  for (const [name, text] of Object.entries({
    sarvam: result.raw_sarvam_transcript,
    whisper: result.raw_whisper_transcript,
    reconciled: result.reconciled_transcript,
  })) {
    systems[name].push(score(item.reference, text));
    const kept = phraseSurvival([...(item.grammarErrors ?? []), ...(item.codeSwitches ?? [])], text);
    phrases[name][0] += kept.found;
    phrases[name][1] += kept.total;
  }
  console.log(`Done ${item.audio}`);
}

if (!systems.sarvam.length) {
  console.log('Nothing was evaluated.');
  process.exit(1);
}
const pct = (v) => (v === null ? '-' : `${(v * 100).toFixed(1)}%`);
console.log(`\n${systems.sarvam.length} recordings. WER and CER: lower is better. Others: higher is better.`);
console.table(Object.fromEntries(Object.entries(systems).map(([name, scores]) => {
  const s = summarise(scores);
  return [name, {
    WER: pct(s.wer), CER: pct(s.cer), English: pct(s.englishWords), Hindi: pct(s.hindiWords), Fillers: pct(s.fillers),
    'Errors and code-switches kept': pct(phrases[name][1] ? phrases[name][0] / phrases[name][1] : null),
    'Mean seconds': (times[name].reduce((a, b) => a + b, 0) / times[name].length / 1000).toFixed(1),
  }];
})));
