import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig({
  plugins: [react()],
  server: {
    port: 3000,
    proxy: {
      '/upload-meter':     { target: 'http://127.0.0.1:8000', changeOrigin: true, secure: false },
      '/calculate':        { target: 'http://127.0.0.1:8000', changeOrigin: true, secure: false },
      '/validate':         { target: 'http://127.0.0.1:8000', changeOrigin: true, secure: false },
      // ADDED COMMA HERE
      '/upload-tariff':    { target: 'http://127.0.0.1:8000', changeOrigin: true, secure: false }, 
      // This line is now correctly parsed as the next property key
      [new RegExp('^/tariffs($|/)')]: { target: 'http://127.0.0.1:8000', changeOrigin: true, secure: false },
      '/customers':        { target: 'http://127.0.0.1:8000', changeOrigin: true, secure: false }
    }
  }
});
