import { createRequire } from 'node:module'
import { fileURLToPath, URL } from 'node:url'
import vue from '@vitejs/plugin-vue'
import { defineConfig } from 'vite'

const require = createRequire(import.meta.url)
const pkg = require('./package.json') as { version: string }
const apiProxyTarget = process.env.VITE_DEV_API_PROXY_TARGET || 'https://backgait.reol2020.cn'

function managementEntry() {
  const aliases = new Map<string, string>([
    ['/control', '/'],
    ['/control/', '/'],
    ['/control/admin.html', '/'],
    ['/control/login', '/login'],
    ['/control/users', '/users'],
    ['/control/ai', '/ai'],
    ['/control/audit', '/audit'],
  ])
  const install = (server: { middlewares: { use: (fn: (req: { url?: string }, res: { statusCode: number; setHeader: (k: string, v: string) => void; end: () => void }, next: () => void) => void) => void } }) => {
    server.middlewares.use((req, res, next) => {
      const pathname = (req.url || '').split('?')[0]
      if (!aliases.has(pathname)) return next()
      res.statusCode = 302
      res.setHeader('Location', `/admin.html#${aliases.get(pathname)}`)
      res.end()
    })
  }
  return { name: 'management-entry', configureServer: install, configurePreviewServer: install }
}

export default defineConfig({
  plugins: [managementEntry(), vue()],
  define: {
    __APP_VERSION__: JSON.stringify(pkg.version),
    'import.meta.env.VITE_APP_VERSION': JSON.stringify(pkg.version),
  },
  resolve: {
    alias: {
      '@': fileURLToPath(new URL('./src', import.meta.url)),
      '@gaitlogic/shared': fileURLToPath(new URL('../../packages/shared/src', import.meta.url)),
    },
  },
  server: {
    port: 5174,
    proxy: {
      '/api': {
        target: apiProxyTarget,
        changeOrigin: true,
      },
    },
  },
  preview: {
    port: 5174,
    proxy: {
      '/api': {
        target: apiProxyTarget,
        changeOrigin: true,
      },
    },
  },
  build: {
    outDir: 'dist',
    emptyOutDir: true,
    rollupOptions: {
      input: {
        main: fileURLToPath(new URL('./index.html', import.meta.url)),
        admin: fileURLToPath(new URL('./admin.html', import.meta.url)),
      },
    },
  },
})
