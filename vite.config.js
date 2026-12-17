import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

// The API server (npm run server) holds the keys. Vite passes requests to it.
const api = `http://127.0.0.1:${process.env.API_PORT || 8787}`;
const proxy = {
  '/health': api,
  '/transcribe': api,
  '/reconcile': api,
  '/api': api,
  '/stream': { target: api, ws: true },
};

export default defineConfig({ plugins: [react()], base: './', server: { proxy }, preview: { proxy } });
