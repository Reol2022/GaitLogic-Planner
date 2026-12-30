<script setup lang="ts">
import { onLaunch } from '@dcloudio/uni-app'
import { auth } from './services/runtime'
import { remember } from './services/return-path'
import { initTheme } from './services/theme'

initTheme()

onLaunch((options) => {
  // #ifdef MP-WEIXIN
  try {
    uni.hideTabBar?.({ animation: false, fail: () => {} })
  } catch { /* ignore unsupported platform call */ }
  // #endif
  if (!auth.state.token) remember(options?.path?.replace(/^\//, ''), options?.query)
  auth.restore().catch(() => { /* Pages present network failures without logging private data. */ })
})
</script>
<style>
/* #ifdef MP-WEIXIN */
@import './styles/tokens-mp.css';
/* #endif */
@import './styles/tokens.css';
@import './styles/layout.css';
@import './styles/v71.css';
</style>
