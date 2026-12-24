import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

/** 16px becomes 1rem. See the first lines of style.css. */
const pxToRem = { postcssPlugin: 'px-to-rem', Declaration(d: { value: string }) { if (/\dpx/.test(d.value)) d.value = d.value.replace(/(\d*\.?\d+)px/g, (_, n) => `${+n / 16}rem`) } }

/** The browser shows a page only once our code has filled it, so moving from page to page never flashes white. */
const waitForPage = { name: 'wait-for-page', transformIndexHtml: { order: 'post' as const, handler: (html: string) => html.replace('<script type="module"', '<script type="module" blocking="render"') } }

export default defineConfig({
  css: { postcss: { plugins: [pxToRem] } },
  plugins: [react(), waitForPage],
  server: { proxy: { '/api': 'http://localhost:8000' } },
})
