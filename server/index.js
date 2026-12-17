import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { createApp } from './app.js';

const root = resolve(dirname(fileURLToPath(import.meta.url)), '..');
try {
  process.loadEnvFile(resolve(root, '.env'));
} catch (error) {
  if (error.code !== 'ENOENT') throw error;
}

const port = Number(process.env.PORT) || 8787;
const host = process.env.HOST || '127.0.0.1';
createApp({ staticDir: resolve(root, 'dist') }).listen(port, host, () => {
  console.log(`Didi server on http://${host}:${port}`);
  console.log(`Sarvam key: ${process.env.SARVAM_API_KEY ? 'found' : 'missing'}, OpenAI key: ${process.env.OPENAI_API_KEY ? 'found' : 'not set (not needed for local Whisper)'}`);
  console.log('For cross-checked transcripts also run: npm run whisper');
});
