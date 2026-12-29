import { ref } from 'vue'

const contextSheetOpen = ref(false)

export function useCoachContextDrawer() {
  return {
    contextSheetOpen,
    openContextSheet: () => {
      contextSheetOpen.value = true
    },
    closeContextSheet: () => {
      contextSheetOpen.value = false
    },
  }
}
