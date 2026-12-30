<template>
  <view class="mp-ambient" aria-hidden="true">
    <view class="mp-orb mp-orb-a" />
    <view class="mp-orb mp-orb-b" />
  </view>
</template>

<style scoped>
.mp-ambient {
  position: fixed;
  left: 0;
  top: 0;
  right: 0;
  bottom: 0;
  pointer-events: none;
  z-index: 0;
  overflow: hidden;
}

.mp-orb {
  position: absolute;
  border-radius: 50%;
  pointer-events: none;
}

.mp-orb-a {
  width: 320px;
  height: 320px;
  top: -110px;
  right: -95px;
  background-image: radial-gradient(circle, var(--gl-glow) 0%, transparent 68%);
}

.mp-orb-b {
  width: 280px;
  height: 280px;
  top: 290px;
  left: -120px;
  background-image: radial-gradient(circle, var(--gl-orb-b) 0%, transparent 70%);
}
</style>
