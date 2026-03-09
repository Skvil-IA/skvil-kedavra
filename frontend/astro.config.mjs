import { defineConfig } from 'astro/config'
import tailwind from '@astrojs/tailwind'

export default defineConfig({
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
