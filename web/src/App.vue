<script setup lang="ts">
import { onLaunch } from '@dcloudio/uni-app';
import { auth } from './services/runtime';
import { remember } from './services/return-path'
onLaunch((options) => {
  if (!auth.state.token) remember(options?.path?.replace(/^\//,''), options?.query)
  auth.restore().catch(() => { /* Pages present network failures without logging private data. */ }); });
</script>
<style>
@import './styles/tokens.css';
@import './styles/layout.css';
@import './styles/v71.css';
</style>
