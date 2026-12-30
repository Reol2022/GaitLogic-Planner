import { defineConfig } from 'vite'
import uni from '@dcloudio/vite-plugin-uni'
export default defineConfig({
  plugins:[uni()],
  server:{port:5173,proxy:{'/api':{target:process.env.VITE_DEV_API_PROXY_TARGET || 'http://127.0.0.1:8000',changeOrigin:true}}}
})
