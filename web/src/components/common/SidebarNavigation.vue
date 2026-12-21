<template>
  <div class="sidebar-navigation-shell">
  <nav class="sidebar-navigation" aria-label="主侧边导航">
    <el-menu ref="menu" class="sidebar-menu" :collapse="collapsed" :collapse-transition="false" :default-active="selection.activePath" router>
      <el-menu-item v-for="item in configured.shortcuts" :key="item.path" :index="item.path" class="sidebar-shortcut">
        <el-icon><component :is="icons[item.icon!]"/></el-icon><template #title><span>{{item.label}}</span></template>
      </el-menu-item>
      <el-menu-item-group class="sidebar-section">
        <el-sub-menu v-for="group in groups" :key="group.id" :index="group.id" popper-class="gaitlogic-sidebar-flyout">
          <template #title><el-icon><component :is="icons[group.icon]"/></el-icon><span>{{group.label}}</span></template>
          <template v-for="item in group.items" :key="item.path">
            <li v-if="item.external" class="sidebar-external" role="none"><a :href="item.path" role="menuitem">{{item.label}}</a></li>
            <el-menu-item v-else :index="item.path">{{item.label}}</el-menu-item>
          </template>
        </el-sub-menu>
      </el-menu-item-group>
    </el-menu>
  </nav>
  <button class="customize-sidebar" type="button" :disabled="!canConfigure" aria-label="自定义菜单" @click="emit('customize')"><el-icon><Setting /></el-icon><span v-if="!collapsed">自定义菜单</span></button>
  </div>
</template>
<script setup lang="ts">
import {computed,nextTick,ref,watch,type Component} from 'vue';
import {useRoute} from 'vue-router';
import type {MenuInstance} from 'element-plus';
import {House,Calendar,Bell,ChatDotRound,TrendCharts,Timer,List,Connection,User,Setting} from '@element-plus/icons-vue';
import {sidebarSelection} from '@/utils/sidebarNavigation';
import {configuredSidebar,defaultSidebarPreferences,type SidebarPreferences} from '@/utils/sidebarPreferences';
const props=defineProps<{collapsed:boolean;admin:boolean;devices:boolean;preferences?:SidebarPreferences;canConfigure?:boolean}>();
const emit=defineEmits<{(event:'customize'):void}>();
const route=useRoute(),menu=ref<MenuInstance>();
const icons:Record<string,Component>={home:House,calendar:Calendar,bell:Bell,chat:ChatDotRound,activity:TrendCharts,recovery:Timer,plan:List,device:Connection,user:User,settings:Setting};
const configured=computed(()=>configuredSidebar(props.admin,props.devices,props.preferences || defaultSidebarPreferences()));
const groups=computed(()=>configured.value.groups);
const selection=computed(()=>sidebarSelection(route.path,groups.value));
// Open the current section on navigation, without closing other sections.
watch([()=>route.path,()=>props.collapsed,groups],async()=>{
  if(props.collapsed)return;
  await nextTick();
  if(selection.value.groupId)menu.value?.open(selection.value.groupId);
},{immediate:true});
</script>
<style scoped>
.sidebar-navigation-shell {
  height: calc(100dvh - 76px);
  display: flex;
  flex-direction: column;
  min-height: 0;
}

.sidebar-navigation {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  overflow-x: hidden;
  overscroll-behavior: contain;
  scrollbar-width: thin;
  scrollbar-color: #334155 transparent;
  padding: 10px 0 18px;
  background: var(--gl-rail-bg, #0f172a);
}

.customize-sidebar {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-shrink: 0;
  width: 100%;
  min-height: 46px;
  padding: 0 20px;
  border: 0;
  border-top: 1px solid var(--gl-rail-border, #1e293b);
  background: var(--gl-rail-bg, #0f172a);
  color: var(--gl-rail-text-muted, #8494aa);
  cursor: pointer;
  text-align: left;
  font-size: 13px;
  font-weight: 500;
  transition: background var(--gl-duration-fast) var(--gl-ease), color var(--gl-duration-fast) var(--gl-ease);
}

.customize-sidebar .el-icon {
  font-size: 17px;
}

.customize-sidebar:hover {
  background: var(--gl-rail-hover, #1e293b);
  color: var(--gl-rail-text-strong, #f8fafc);
}

.customize-sidebar:focus-visible {
  outline: 2px solid #38bdf8;
  outline-offset: -3px;
}

.customize-sidebar:disabled {
  opacity: 0.4;
  cursor: default;
}

.sidebar-navigation::-webkit-scrollbar {
  width: 5px;
}

.sidebar-navigation::-webkit-scrollbar-thumb {
  background: #334155;
  border-radius: 3px;
}

.sidebar-menu {
  border: 0;
  background: transparent;
  width: 100%;
  --el-menu-bg-color: var(--gl-rail-bg, #0f172a);
  --el-menu-hover-bg-color: var(--gl-rail-hover, #1e293b);
  --el-menu-text-color: var(--gl-rail-text, #cbd5e1);
  --el-menu-active-color: var(--gl-rail-text-strong, #f8fafc);
}

.sidebar-navigation :deep(.el-menu-item),
.sidebar-navigation :deep(.el-sub-menu__title) {
  position: relative;
  margin: 2px 10px;
  border-radius: var(--gl-radius-sm, 8px);
  height: 42px;
  line-height: 42px;
  padding-left: 14px !important;
  padding-right: 14px !important;
  font-size: 14px;
  font-weight: 500;
  letter-spacing: 0;
  color: var(--gl-rail-text, #cbd5e1);
  transition: background var(--gl-duration-fast) var(--gl-ease), color var(--gl-duration-fast) var(--gl-ease);
}

.sidebar-navigation :deep(.el-menu-item .el-icon),
.sidebar-navigation :deep(.el-sub-menu__title > .el-icon:not(.el-sub-menu__icon-arrow)) {
  font-size: 17px;
  width: 20px;
  margin-right: 11px;
  color: #38bdf8;
  flex-shrink: 0;
}

.sidebar-navigation :deep(.sidebar-shortcut > .el-icon) {
  color: #2dd4bf;
  font-size: 17px;
}

.sidebar-navigation :deep(.el-sub-menu__icon-arrow) {
  font-size: 12px;
  color: var(--gl-rail-text-muted, #8494aa);
  right: 14px;
  width: 14px;
  margin: 0;
}

.sidebar-navigation :deep(.el-sub-menu.is-opened > .el-sub-menu__title) {
  background: transparent;
  color: var(--gl-rail-text-strong, #f8fafc);
}

.sidebar-navigation :deep(.el-sub-menu > .el-menu) {
  background: transparent;
  padding: 2px 0 6px;
}

.sidebar-navigation :deep(.el-sub-menu .el-menu-item) {
  padding-left: 44px !important;
  margin: 1px 10px;
  height: 36px;
  line-height: 36px;
  font-size: 13px;
  font-weight: 450;
  min-width: 0;
  color: #94a3b8;
}

.sidebar-navigation :deep(.el-menu-item:hover),
.sidebar-navigation :deep(.el-sub-menu__title:hover) {
  background: var(--gl-rail-hover, #1e293b);
  color: var(--gl-rail-text-strong, #f8fafc);
}

.sidebar-navigation :deep(.el-menu-item.is-active) {
  background: var(--gl-rail-active, #233248);
  color: var(--gl-rail-text-strong, #f8fafc);
  font-weight: 600;
}

.sidebar-navigation :deep(.el-menu-item.is-active)::before,
.sidebar-navigation :deep(.el-sub-menu.is-active:not(.is-opened) > .el-sub-menu__title)::before {
  content: "";
  position: absolute;
  left: 0;
  top: 8px;
  bottom: 8px;
  width: 3px;
  border-radius: 0 3px 3px 0;
  background: #2dd4bf;
}

.sidebar-navigation :deep(.el-sub-menu.is-active > .el-sub-menu__title) {
  color: var(--gl-rail-text-strong, #f8fafc);
}

.sidebar-navigation :deep(.el-menu-item.is-active .el-icon) {
  color: #2dd4bf;
}

.sidebar-navigation :deep(.el-menu-item-group__title) {
  display: none;
}

.sidebar-navigation :deep(.sidebar-section) {
  margin-top: 10px;
  padding-top: 10px;
  border-top: 1px solid var(--gl-rail-border, #1e293b);
}

.sidebar-external {
  list-style: none;
}

.sidebar-external a {
  display: block;
  margin: 1px 10px;
  padding: 0 14px 0 44px;
  min-height: 36px;
  line-height: 36px;
  border-radius: var(--gl-radius-sm, 8px);
  text-decoration: none;
  color: #94a3b8;
  font-size: 13px;
}

.sidebar-external a:hover {
  background: var(--gl-rail-hover, #1e293b);
  color: #ffffff;
}

.sidebar-external a:focus-visible {
  outline: 2px solid #38bdf8;
  outline-offset: -2px;
}

.sidebar-navigation :deep(.el-menu--collapse) {
  width: 68px;
}

.sidebar-navigation :deep(.el-menu--collapse > .el-menu-item),
.sidebar-navigation :deep(.el-menu--collapse .el-sub-menu > .el-sub-menu__title) {
  margin: 2px 8px;
  padding-left: 16px !important;
  padding-right: 16px !important;
}

.sidebar-navigation :deep(.el-menu--collapse .el-sub-menu__title > span) {
  display: none;
}

:global(.gaitlogic-sidebar-flyout) {
  --el-menu-bg-color: #162033;
  --el-menu-text-color: #cbd5e1;
  --el-menu-hover-bg-color: #233248;
  --el-menu-active-color: #ffffff;
  border-color: #1e293b !important;
  border-radius: 10px !important;
}

:global(.gaitlogic-sidebar-flyout .el-menu-item.is-active) {
  background: #233248;
  border-left: 3px solid #2dd4bf;
}

:global(.gaitlogic-sidebar-flyout .sidebar-external a) {
  display: block;
  padding: 0 18px;
  line-height: 40px;
  color: #cbd5e1;
  text-decoration: none;
}
</style>
