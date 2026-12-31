/* Builds the Svelte deck builder into src/magic_collector/static/build/ (ADR 0009).
 *
 * One classic IIFE script plus one stylesheet, with fixed names: url_for('static', ...)
 * adds ?v=<mtime>, so the names carry no hash. The output is committed, and CI checks
 * that `npm run build` reproduces it. No library mode (it inlines assets as data: URLs)
 * and no dev server (it needs inline scripts and styles, which the CSP forbids).
 */
import { fileURLToPath } from 'node:url';

import { svelte } from '@sveltejs/vite-plugin-svelte';
import { defineConfig } from 'vite';

const here = (path: string): string => fileURLToPath(new URL(path, import.meta.url));

export default defineConfig({
    root: here('.'),
    publicDir: false,
    plugins: [svelte({ emitCss: true, compilerOptions: { css: 'external' } })],
    build: {
        outDir: here('../../src/magic_collector/static/build'),
        emptyOutDir: true,
        sourcemap: false,
        cssCodeSplit: false,
        modulePreload: false,
        copyPublicDir: false,
        rolldownOptions: {
            input: here('src/main.ts'),
            output: {
                format: 'iife',
                entryFileNames: 'deck-builder.js',
                assetFileNames: 'deck-builder[extname]',
            },
        },
    },
});
