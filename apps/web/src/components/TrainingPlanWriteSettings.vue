<template>
  <section v-if="policy" class="panel gl-write-policy-card" aria-label="AI 训练计划写入权限设置">
    <SettingRow
      title="AI 训练计划写入权限"
      description="只适用于你的本地未开始课表，不会修改训练日志或下发手表。"
      :disabled="busy"
      :loading="busy"
      stacked-on-mobile
    >
      <el-select
        class="gl-write-policy-select"
        aria-label="AI 训练计划写入权限"
        :model-value="policy.mode"
        :disabled="busy"
        :loading="busy"
        @change="changeMode"
      >
        <el-option label="禁止 AI 写入" value="DISABLED" />
        <el-option label="每次写入需要确认" value="REQUIRE_APPROVAL" />
        <el-option
          v-if="policy.direct_write_enabled || policy.mode === 'DIRECT_WRITE'"
          label="允许已授权客户端直接写入"
          value="DIRECT_WRITE"
          :disabled="!policy.direct_write_enabled"
        />
      </el-select>

      <template v-if="error" #error>
        <p role="alert">{{ error }}</p>
      </template>
    </SettingRow>
  </section>
</template>

<script setup lang="ts">
import { onMounted, ref } from "vue";
import { ElMessageBox } from "element-plus";
import request from "@/api/request";
import { SettingRow } from "@/design-system";

type Mode = "DISABLED" | "REQUIRE_APPROVAL" | "DIRECT_WRITE";
type Policy = { mode: Mode; direct_write_enabled: boolean };
const policy = ref<Policy | null>(null);
const busy = ref(false);
const error = ref("");
const path = "/training-plan-write/policy";

onMounted(async () => {
  try {
    policy.value = await request.get<Policy>(path, { skipErrorMessage: true });
  } catch {
    /* feature not exposed on this installation */
  }
});

async function changeMode(mode: Mode) {
  if (busy.value || !policy.value || mode === policy.value.mode) return;
  busy.value = true;
  error.value = "";
  try {
    if (mode === "DIRECT_WRITE") {
      await ElMessageBox.confirm(
        "拥有独立写入授权的 AI 客户端可以不经逐次确认修改你的未开始课表。你可随时关闭。",
        "开启直接写入",
        {
          confirmButtonText: "开启直接写入",
          cancelButtonText: "保持逐次确认",
        },
      );
    }
    policy.value = await request.put<Policy>(
      path,
      { mode, confirm_direct_write: mode === "DIRECT_WRITE" },
      { skipErrorMessage: true },
    );
  } catch (cause) {
    if (cause !== "cancel" && cause !== "close") {
      error.value = "未收到更新结果，请重新读取权限核对。";
      try {
        policy.value = await request.get<Policy>(path, { skipErrorMessage: true });
      } catch {
        /* do not assume a failed response means the write was not saved */
      }
    }
  } finally {
    busy.value = false;
  }
}
</script>

<style scoped>
.gl-write-policy-card {
  padding: 0;
  overflow: hidden;
  border: 1px solid var(--edge);
  border-radius: var(--radius-lg);
  background: var(--paper);
  box-shadow: var(--sh);
}

.gl-write-policy-select {
  width: 248px;
}

@media (max-width: 640px) {
  .gl-write-policy-select {
    width: 100%;
  }
}
</style>
