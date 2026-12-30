import App from './App.vue'
import { createSSRApp } from 'vue'
// #ifdef H5
import './styles/effects-h5.css'
import { initVisualEffects } from './services/effects'
// #endif

export function createApp() {
  // #ifdef H5
  initVisualEffects()
  // #endif
  const app = createSSRApp(App)
  return { app }
}
