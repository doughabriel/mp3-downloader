import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
// https://vitejs.dev/config/
export default defineConfig({
    plugins: [react()],
    build: {
        // Emit to the repo-root dist/ folder that tauri.conf.json points at
        // (frontendDist: "../dist"). Building into frontend/dist instead would
        // leave the installer bundling a stale copy. outDir is relative to this
        // config file.
        outDir: '../dist',
        emptyOutDir: true,
    },
    server: {
        host: '127.0.0.1',
        port: 5173,
    },
});
