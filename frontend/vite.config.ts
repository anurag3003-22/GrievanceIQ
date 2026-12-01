import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig({
  plugins: [react()],
  build: {
    // Keep the initial shell small: vendor code is split into cacheable
    // chunks, and page-level imports are lazy-loaded in App.tsx.
    rollupOptions: {
      output: {
        manualChunks(id) {
          if (!id.includes('node_modules')) return
          if (id.includes('/recharts/')) return 'charts'
          if (id.includes('/victory-vendor/') || id.includes('/d3-')) return 'charts-vendor'
          if (id.includes('/leaflet/') || id.includes('/react-leaflet/')) return 'maps'
          if (
            id.includes('/react/') ||
            id.includes('/react-dom/') ||
            id.includes('/scheduler/')
          ) {
            return 'react'
          }
          // Let Rollup place everything else to avoid circular chunk graphs.
          return undefined
        },
      },
    },
  },
  server: {
    port: 5173,
    proxy: {
      '/api': {
        target: 'http://127.0.0.1:8000',
        changeOrigin: true,
      },
    },
  },
})
