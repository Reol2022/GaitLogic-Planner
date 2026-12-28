<template>
  <ThemeProvider>
    <router-view v-if="route.meta.public" v-slot="{ Component }">
      <Transition name="gl-route" mode="out-in">
        <component :is="Component" :key="route.path" />
      </Transition>
    </router-view>
    <AppLayout v-else />
    <AuthDialog />
  </ThemeProvider>
</template>

<script setup lang="ts">
import { useRoute } from 'vue-router'
import { ThemeProvider } from '@/design-system'
import AppLayout from '@/layouts/AppLayout.vue'
import AuthDialog from '@/components/AuthDialog.vue'

const route = useRoute()
</script>
