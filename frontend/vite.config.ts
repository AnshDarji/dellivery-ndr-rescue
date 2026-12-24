import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

/** 16px becomes 1rem. See the first lines of style.css. */
const pxToRem = { postcssPlugin: 'px-to-rem', Declaration(d: { value: string }) { if (/\dpx/.test(d.value)) d.value = d.value.replace(/(\d*\.?\d+)px/g, (_, n) => `${+n / 16}rem`) } }

export default defineConfig({
  css: { postcss: { plugins: [pxToRem] } },
  plugins: [react()],
  server: { proxy: { '/api': 'http://localhost:8000' } },
})
