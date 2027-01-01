import { defineConfig } from '@playwright/test'

export default defineConfig({
  testDir:'./e2e', workers:1, timeout:90000, expect:{timeout:15000},
  use:{actionTimeout:15000,baseURL:'http://127.0.0.1:18723', launchOptions:{executablePath:process.env.E2E_BROWSER}},
  webServer:[
    {command:'node node_modules/vite/bin/vite.js --host 127.0.0.1 --port 18723 --strictPort',
      url:'http://127.0.0.1:18723',reuseExistingServer:false}
  ]
})
