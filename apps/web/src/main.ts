import { createApp } from 'vue'
import ElementPlus from 'element-plus'
import zhCn from 'element-plus/es/locale/lang/zh-cn'
import 'element-plus/dist/index.css'

// Strict V7.1 Design System import order (never overridden by legacy or fallback sheets)
import './styles/tokens.css'
import './styles/global.css'
import './styles/mobile-experience.css'
import './design-system/tokens.css'
import './design-system/glass.css'
import './design-system/motion.css'
import './design-system/legacy-bridge.css'

import App from './App.vue'
import PageHeader from './components/PageHeader.vue'
import router from './router'
import { initTheme } from './design-system'

initTheme()

createApp(App)
  .component('PageHeader', PageHeader)
  .use(router)
  .use(ElementPlus, { locale: zhCn })
  .mount('#app')
