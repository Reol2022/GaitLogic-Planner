<template>
  <!-- Ambient parallax orbs: rendered directly in root shell for BOTH mobile & desktop -->
  <div class="gl-ambient" aria-hidden="true">
    <i class="gl-ambient__orb gl-ambient__orb--1" />
    <i class="gl-ambient__orb gl-ambient__orb--2" />
  </div>
</template>

<style scoped>
.gl-ambient {
  position: fixed;
  inset: 0;
  pointer-events: none;
  z-index: var(--z-ambient);
  overflow: hidden;
}

.gl-ambient__orb {
  position: absolute;
  border-radius: 50%;
  will-change: transform;
  transition: background-color 0.45s ease, opacity 0.4s ease;
}

.gl-ambient__orb--1 {
  width: 280px;
  height: 230px;
  top: -55px;
  right: -60px;
  background: var(--vivid);
  opacity: var(--orb-a);
  filter: blur(58px);
  transform: translate3d(0, calc(var(--scroll-y, 0) * -0.15px), 0);
}

.gl-ambient__orb--2 {
  width: 240px;
  height: 240px;
  top: 310px;
  left: -88px;
  background: color-mix(in srgb, var(--a) 78%, var(--vivid));
  opacity: var(--orb-b);
  filter: blur(60px);
  transform: translate3d(0, calc(var(--scroll-y, 0) * -0.09px), 0);
}

@media (min-width: 1024px) {
  .gl-ambient__orb--1 {
    width: 480px;
    height: 380px;
    top: -120px;
    right: 6%;
    filter: blur(88px);
    transform: translate3d(0, calc(var(--scroll-y, 0) * -0.12px), 0);
  }

  .gl-ambient__orb--2 {
    width: 400px;
    height: 400px;
    top: auto;
    bottom: -130px;
    left: 16%;
    filter: blur(92px);
    transform: translate3d(0, calc(var(--scroll-y, 0) * -0.06px), 0);
  }
}
</style>
