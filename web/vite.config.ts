import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

const backendPort = process.env.EML_PORT ?? '8000'
const frontendPort = Number(process.env.WEB_PORT ?? 5173)

export default defineConfig({
  plugins: [react()],
  server: {
    port: frontendPort,
    proxy: {
      '/api': `http://localhost:${backendPort}`,
    },
  },
})
