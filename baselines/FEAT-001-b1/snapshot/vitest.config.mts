// Web unit tests only. Locked with the first feature's tests, so change it before that.
import { fileURLToPath } from 'node:url';
import { defineConfig } from 'vitest/config';

export default defineConfig({
  // Next.js leaves JSX untouched in tsconfig, so compile it here.
  oxc: { jsx: { runtime: 'automatic' } },
  resolve: { alias: { '@': fileURLToPath(new URL('./apps/web', import.meta.url)) } },
  test: { environment: 'jsdom', include: ['tests/unit/web/**/*.test.{ts,tsx}'] },
});
