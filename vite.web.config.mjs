import { execFileSync } from 'node:child_process'
import { cpSync } from 'node:fs'
import { resolve } from 'node:path'
import vue from "./legacy/web/node_modules/@vitejs/plugin-vue/dist/index.mjs";
import { defineConfig } from "./legacy/web/node_modules/vite/dist/node/index.js";
import { createRequire } from "node:module";
import { fileURLToPath } from "node:url";

const require = createRequire(import.meta.url);
const packageJson = require("./legacy/web/package.json");
const webRoot = fileURLToPath(new URL("./legacy/web/", import.meta.url));
const srcRoot = fileURLToPath(new URL("./legacy/web/src/", import.meta.url));
const apiProxyTarget = process.env.VITE_DEV_API_PROXY_TARGET || "http://127.0.0.1:8000";

// Canonical management entry is a separate HTML page on the same dev server.
// Keep old /control bookmarks from falling through to the runner SPA/login.
function managementEntry() {
  const aliases = new Map([
    ['/control', '/'], ['/control/', '/'], ['/control/admin.html', '/'],
    ['/control/login', '/login'], ['/control/users', '/users'],
    ['/control/ai', '/ai'], ['/control/audit', '/audit'],
  ]);
  const install = (server) => { server.middlewares.use((req, res, next) => {
    const pathname = (req.url || '').split('?')[0];
    if (!aliases.has(pathname)) return next();
    res.statusCode = 302;
    res.setHeader('Location', `/admin.html#${aliases.get(pathname)}`);
    res.end();
  }); };
  return { name: 'management-entry', configureServer: install, configurePreviewServer: install };
}

export default defineConfig({
  root: webRoot,
  cacheDir: "../web-vite-cache",
  plugins: [managementEntry(), vue(), {
    name: 'gaitlogic-unified-runner',
    apply: 'build',
    buildStart() {
      const cwd = resolve(webRoot,'../../web')
      execFileSync(process.execPath,['node_modules/@dcloudio/vite-plugin-uni/bin/uni.js','build','-p','h5'],{cwd,stdio:'inherit'})
    },
    writeBundle() {
      cpSync(resolve(webRoot,'../../web/dist/build/h5'),resolve(webRoot,'../../web-dist'),{recursive:true})
    }
  }],
  define: {
    __APP_VERSION__: JSON.stringify(packageJson.version),
    "import.meta.env.VITE_APP_VERSION": JSON.stringify(packageJson.version),
  },
  resolve: {
    alias: {
      "@": srcRoot,
    },
  },
  server: {
    port: 5173,
    proxy: {
      "/api": {
        target: apiProxyTarget,
        changeOrigin: true,
      },
    },
  },
  preview: {
    port: 5173,
    proxy: {
      "/api": {
        target: apiProxyTarget,
        changeOrigin: true,
      },
    },
  },
  build: {
    outDir: "../../web-dist",
    emptyOutDir: false,
    rollupOptions: {
      input: {
        admin: fileURLToPath(new URL('./legacy/web/admin.html', import.meta.url)),
      },
    },
  },
});
