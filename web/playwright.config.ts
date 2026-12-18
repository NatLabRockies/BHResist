import { defineConfig } from '@playwright/test';

const baseURL = 'http://127.0.0.1:4298/browser/';

export default defineConfig({
  testDir: 'tests',
  use: { baseURL, channel: process.env.BROWSER_CHANNEL },
  webServer: {
    command: 'uv run --locked --project .. python scripts/serve.py 4298 dist/bhresist',
    url: baseURL,
    stderr: 'ignore',
  },
});
