import { defineConfig, loadEnv } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, '.', '')

  return {
    plugins: [react()],
    server: {
      port: 5173,
      proxy: {
        '/docs': env.MODELATLAS_API_URL || 'http://127.0.0.1:8000',
        '/openapi.json': env.MODELATLAS_API_URL || 'http://127.0.0.1:8000',
        '/api': {
          target: env.MODELATLAS_API_URL || 'http://127.0.0.1:8000',
          changeOrigin: true,
        },
      },
    },
    test: {
      include: ['src/test/**/*.test.{ts,tsx}'],
      environment: 'jsdom',
      setupFiles: './src/test/setup.ts',
      globals: true,
    },
  }
})
