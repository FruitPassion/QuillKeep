import { defineConfig } from 'vite';

import tailwindcss from '@tailwindcss/vite';

import ViteRails from 'vite-plugin-rails';

process.env.VITE_RUBY_CONFIG_PATH = 'vite_django_config.json';

const config = defineConfig({
  plugins: [
    ViteRails({
      fullReload: {
        // Reload the page when a Django template changes (Tailwind classes live there).
        overridePaths: [
          'templates/**/*.html',
          'apps/**/templates/**/*.html',
        ],
        delay: 1000,
      },
      compress: false,
    }),

    tailwindcss(),

  ],

  server: {
    // The pages are served from https://localhost (nginx) while Vite listens on :3036.
    // Without an origin, asset URLs found in CSS (fonts, images) are emitted as
    // `/static/@fs/...` and the browser requests them from nginx (404).
    origin: 'http://localhost:3036',
  },

  build: {
    // The output dir (public/static) is outside Vite's root, so it is not emptied by default:
    // old hashed builds would pile up in it (and in the Docker image).
    emptyOutDir: true,
  },

});

export default config;
