import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

// The backend serves the built app at /forge and the API at /forge/api.
export default defineConfig({
  base: '/forge/',
  plugins: [react()],
  build: { outDir: 'dist', emptyOutDir: true },
  server: { proxy: { '/forge/api': 'http://localhost:8000' } },
});
