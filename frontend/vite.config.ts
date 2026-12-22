import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react()],
  // Relative paths, so the built site also works in a subfolder like
  // teghsingh123.github.io/nba-trade-gm/
  base: './',
})
