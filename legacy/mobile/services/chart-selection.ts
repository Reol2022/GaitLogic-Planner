import { ref } from 'vue'

export const activeChart = ref(0)
let lastChartId = 0

export function nextChartId(): number {
  lastChartId += 1
  return lastChartId
}

export function dismissChartSelection(): void {
  activeChart.value = 0
}
