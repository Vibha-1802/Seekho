import { createHash } from 'node:crypto';
import { existsSync, mkdirSync, readFileSync, renameSync, writeFileSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { auditionPlan, libraryPlan } from './audioPlan.js';

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const API = 'https://api.sarvam.ai/text-to-speech';
const RUPEES_PER_10K = { 'bulbul:v3': 30, 'bulbul:v4-flash': 20 }; // before GST
const MANIFEST = 'src/data/audioManifest.json';

const hash = (body) => createHash('sha256').update(JSON.stringify(body)).digest('hex').slice(0, 16);
const sleep = (ms) => new Promise((done) => setTimeout(done, ms));
const chars = (items) => items.reduce((sum, item) => sum + item.body.text.length, 0);

export function estimate(items) {
  const characters = chars(items);
  const rupees = items.reduce((sum, i) => sum + (i.body.text.length * RUPEES_PER_10K[i.body.model]) / 10000, 0);
  return { files: items.length, characters, rupees: Math.round(rupees * 100) / 100 };
}

async function synthesize(item, apiKey, fetchImpl, wait) {
  for (let attempt = 1; ; attempt += 1) {
    const response = await fetchImpl(API, {
      method: 'POST',
      headers: { 'api-subscription-key': apiKey, 'Content-Type': 'application/json' },
      body: JSON.stringify(item.body),
      signal: AbortSignal.timeout(60_000),
    });
    if (response.ok) {
      const audio = (await response.json()).audios?.[0];
      if (!audio) throw new Error(`${item.key}: the response held no audio`);
      return Buffer.from(audio, 'base64');
    }
    // Only rate limits are retried, so a failing request cannot use up credits.
    if (response.status !== 429 || attempt === 4) {
      throw new Error(`${item.key}: HTTP ${response.status} ${(await response.text()).slice(0, 300)}`);
    }
    await wait(attempt * 5000);
  }
}

/** Generate the files that are missing (or all of them with force). */
export async function generate(items, { apiKey, root = ROOT, force = false, manifest = false,
  fetchImpl = fetch, wait = sleep, log = console.log } = {}) {
  const manifestPath = resolve(root, MANIFEST);
  const entries = manifest && existsSync(manifestPath) ? JSON.parse(readFileSync(manifestPath, 'utf8')) : {};
  const result = { made: 0, skipped: 0, stale: [] };

  for (const item of items) {
    const target = resolve(root, item.path);
    if (existsSync(target) && !force) {
      result.skipped += 1;
      if (manifest && entries[item.key]?.hash !== hash(item.body)) result.stale.push(item.key);
      continue;
    }
    const audio = await synthesize(item, apiKey, fetchImpl, wait);
    mkdirSync(dirname(target), { recursive: true });
    writeFileSync(`${target}.part`, audio); // never leave a half-written clip behind
    renameSync(`${target}.part`, target);
    result.made += 1;
    log(`  made ${item.path}`);
    if (manifest) {
      const { file, displayText, speechText, body } = item;
      entries[item.key] = { file, displayText, speechText, speaker: body.speaker, model: body.model, hash: hash(body) };
      // Saved after each clip, so an interrupted run keeps what it paid for.
      mkdirSync(dirname(manifestPath), { recursive: true });
      writeFileSync(manifestPath, `${JSON.stringify(entries, null, 2)}\n`);
    }
    await wait(500); // stay well under the 150 requests a minute limit
  }
  return result;
}

const USAGE = `Usage:
  npm run audio:estimate                 count files, characters and cost (no API calls)
  npm run audio:audition                 5 audition clips into auditions/
  npm run audio:generate -- --approved   the full library into public/audio/
Options:
  --force               regenerate files that already exist
  --character=pari      only one of: didi, bhaiya, pari, buddy, bruno
  --model=bulbul:v4-flash   auditions only, to compare the newer voices`;

async function main(argv) {
  const [command, ...flags] = argv;
  const value = (name) => flags.find((f) => f.startsWith(`--${name}=`))?.split('=')[1];
  const only = value('character');
  const model = value('model');
  const force = flags.includes('--force');

  if (!['estimate', 'audition', 'generate'].includes(command)) return console.log(USAGE);
  if (model && (command !== 'audition' || !RUPEES_PER_10K[model])) {
    throw new Error('--model takes bulbul:v3 or bulbul:v4-flash, with audition only');
  }

  const pick = (items) => (only ? items.filter((i) => i.character === only) : items);
  const items = pick(command === 'audition' ? auditionPlan(model) : libraryPlan());
  if (!items.length) throw new Error(`No character called "${only}"`);

  const pending = force ? items : items.filter((i) => !existsSync(resolve(ROOT, i.path)));
  const show = (label, list) => {
    const { files, characters, rupees } = estimate(list);
    console.log(`${label}: ${files} files, ${characters} characters, about Rs ${rupees} + GST`);
  };
  if (command === 'estimate') show('Auditions', pick(auditionPlan()));
  show(command === 'audition' ? 'Auditions' : 'Full library', items);
  show('Still to generate', pending);
  if (command === 'estimate') return;

  if (command === 'generate' && !flags.includes('--approved')) {
    console.log('\nNothing was generated. Listen to the auditions first, then run:\n  npm run audio:generate -- --approved');
    return;
  }

  try {
    process.loadEnvFile(resolve(ROOT, '.env'));
  } catch (error) {
    if (error.code !== 'ENOENT') throw error;
  }
  const apiKey = process.env.SARVAM_API_KEY?.trim();
  if (pending.length && !apiKey) {
    throw new Error(`No API key. Create ${resolve(ROOT, '.env')} with the line:\n  SARVAM_API_KEY=your_key_here`);
  }

  const result = await generate(items, { apiKey, force, manifest: command === 'generate' });
  console.log(`\nMade ${result.made}, skipped ${result.skipped} existing.`);
  if (result.stale.length) {
    console.log(`Out of date (text or voice changed since they were made): ${result.stale.length}\n  ${result.stale.join('\n  ')}\nRe-run with --force to replace them.`);
  }
}

if (import.meta.url === pathToFileURL(process.argv[1] ?? '').href) {
  main(process.argv.slice(2)).catch((error) => {
    console.error(error.message);
    process.exitCode = 1;
  });
}
