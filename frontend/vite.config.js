import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'
import { VitePWA } from 'vite-plugin-pwa'

// Entwicklung: API und Server-Seiten an Django (manage.py runserver) weiterreichen
const proxy = {
  '/api': 'http://localhost:8000',
  '/e/': 'http://localhost:8000',
  '/status': 'http://localhost:8000',
  '/verwaltung': 'http://localhost:8000',
}

export default defineConfig({
  plugins: [
    vue(),
    VitePWA({
      registerType: 'autoUpdate',
      includeAssets: ['icon.svg'],
      manifest: {
        name: 'Fuhrpark-App',
        short_name: 'Fuhrpark',
        description: 'Mängel melden, Kundendienst anfordern, Fahrzeug übernehmen',
        lang: 'de',
        start_url: '/',
        display: 'standalone',
        background_color: '#f4f5f7',
        theme_color: '#1f3a5f',
        icons: [
          { src: 'icon.svg', sizes: 'any', type: 'image/svg+xml', purpose: 'any maskable' },
        ],
      },
      workbox: {
        // API, Statusseite, Bestätigungslinks und Verwaltung nie aus dem Cache bedienen
        navigateFallbackDenylist: [/^\/api\//, /^\/status\//, /^\/e\//, /^\/verwaltung/],
      },
    }),
  ],
  server: { proxy },
  preview: { proxy },
})
