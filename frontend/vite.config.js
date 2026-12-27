import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

// API is relative (`VITE_API_URL` empty). Without a proxy, Vite's SPA fallback
// answers `/business/1` with index.html and HTTP 200, so the loader treats HTML
// as the business profile and never leaves "Loading Cognexa…".
const API_TARGET = process.env.VITE_DEV_API || 'http://127.0.0.1:8000';
const API_PREFIXES = [
  '/health',
  '/memory',
  '/search',
  '/ai',
  '/settings',
  '/generate-post',
  '/generate-campaign',
  '/competitors',
  '/trends',
  '/check-post',
  '/assistant',
  '/simulator',
  '/creators',
  '/recommendations',
  '/learn',
  '/analyze',
  '/posts',
  '/connectors',
  '/business',
  '/reset-demo',
];

export default defineConfig({
  base: process.env.VITE_BASE_PATH || '/',
  plugins: [react()],
  server: {
    proxy: Object.fromEntries(API_PREFIXES.map((prefix) => [prefix, { target: API_TARGET, changeOrigin: true }])),
  },
});
