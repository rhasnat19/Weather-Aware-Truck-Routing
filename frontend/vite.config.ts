/// <reference types="vitest/config" />
import react, { reactCompilerPreset } from '@vitejs/plugin-react'
import babel from '@rolldown/plugin-babel'
import { defineConfig } from 'vite'

export default defineConfig({
  plugins: [react(), babel({ presets: [reactCompilerPreset()] })],
  server: {
    // Same-origin API calls in dev, so no CORS is needed locally.
    proxy: { '/api': 'http://127.0.0.1:8000' },
  },
  build: {
    // Only the lazy map chunk (MapLibre itself, about 1.1 MB) is over the default 500 kB.
    chunkSizeWarningLimit: 1150,
    rolldownOptions: {
      output: {
        codeSplitting: {
          // React alone, for caching; MUI stays with the chunks that use it so first load does not grow.
          groups: [{ name: 'react', test: /node_modules[\\/](react|react-dom|scheduler)[\\/]/ }],
        },
      },
    },
  },
  test: {
    environment: 'jsdom',
    setupFiles: ['./src/test/setup.ts'],
    unstubGlobals: true,
    restoreMocks: true,
    // Real typing and the place-search pause take up to 12 s per test on a 4x slower CPU; a hang still fails.
    testTimeout: 30_000,
  },
})
