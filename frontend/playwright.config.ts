import { defineConfig } from '@playwright/test'

// Les tests de bout en bout lisent l'API réelle sur l'extrait de rejeu : l'API doit déjà tourner
// (voir frontend/README et api/README). VOLS_CAPTURE_DIR reçoit les captures, hors du dépôt.
export default defineConfig({
  testDir: './e2e',
  timeout: 30_000,
  use: { baseURL: 'http://127.0.0.1:5173', viewport: { width: 1280, height: 800 }, locale: 'fr-FR' },
  projects: [{ name: 'chromium', use: { browserName: 'chromium' } }, { name: 'firefox', use: { browserName: 'firefox' } }],
  webServer: { command: 'npm run dev -- --host 127.0.0.1', url: 'http://127.0.0.1:5173', reuseExistingServer: true },
})
