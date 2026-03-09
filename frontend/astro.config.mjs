import { defineConfig } from 'astro/config'
import tailwind from '@astrojs/tailwind'

const isGHPages = process.env.GITHUB_PAGES === 'true'

export default defineConfig({
  ...(isGHPages && {
    site: 'https://skvil-ia.github.io',
    base: '/skvil-kedavra',
  }),
  integrations: [tailwind({ applyBaseStyles: false })],
  build: {
    // directory format: pages/privacy.astro → dist/privacy/index.html (served at /privacy/)
    // pages/pt-br/index.astro → dist/pt-br/index.html (served at /pt-br/)
    format: 'directory',
  },
  i18n: {
    defaultLocale: 'en',
    locales: ['en', 'pt-br'],
    routing: { prefixDefaultLocale: false },
  },
})
