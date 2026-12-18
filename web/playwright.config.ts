import { defineConfig } from '@playwright/test';

const baseURL = 'http://127.0.0.1:4298/browser/';

export default defineConfig({
  testDir: 'tests',
  use: { baseURL, channel: process.env.BROWSER_CHANNEL },
  webServer: {
    command: 'uv run --locked --project .. python -m http.server 4298 --directory dist/bhresist --bind 127.0.0.1',
    url: baseURL,
    stderr: 'ignore',
  },
});
