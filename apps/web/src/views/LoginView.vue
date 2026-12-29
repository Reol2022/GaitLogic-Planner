<template>
  <main class="auth-page login-auth-page">
    <header class="login-topbar">
      <div class="login-brand">
        <AppIcon name="logo" :size="20" color="var(--vivid)" />
        <span>GaitLogic</span>
      </div>
    </header>

    <section class="login-stage">
      <div class="login-caption">
        <span>训练计划 · 日志 · 配速</span>
        <strong>把每一周训练，变成可追踪的进步。</strong>
      </div>

      <section class="auth-panel login-panel">
        <h2>登录</h2>
        <div class="login-divider"></div>

        <el-form ref="formRef" :model="form" :rules="rules" label-position="top" @submit.prevent="handleLogin">
          <el-form-item label="用户名" prop="username">
            <el-input
              v-model.trim="form.username"
              autocomplete="username"
              size="large"
            />
          </el-form-item>
          <el-form-item label="密码" prop="password">
            <el-input
              v-model="form.password"
              autocomplete="current-password"
              show-password
              size="large"
              type="password"
            />
          </el-form-item>
          <div class="login-options">
            <span class="login-hint">忘记密码请联系管理员</span>
          </div>
          <el-alert v-if="loginError" class="login-error" :title="loginError" type="error" :closable="false" show-icon role="alert" />
          <el-button class="auth-submit" type="primary" :loading="loading" size="large" native-type="submit">
            登录
          </el-button>
        </el-form>

        <div v-if="allowPublicRegistration" class="auth-switch">
          还没有账号？
          <router-link to="/register">立即注册</router-link>
        </div>
      </section>
    </section>

    <SiteFilingFooter variant="dark" />
  </main>
</template>

<script setup lang="ts">
import { onMounted, reactive, ref } from "vue";
import { useRoute, useRouter } from "vue-router";
import type { FormInstance, FormRules } from "element-plus";
import { ElMessage } from "element-plus";
import { getLoginErrorMessage, loginUser, setStoredToken } from "@/api/auth";
import { getSystemSettings } from "@/api/systemSettings";
import SiteFilingFooter from "@/components/SiteFilingFooter.vue";
import { AppIcon } from "@/design-system";
import type { UserLoginPayload } from "@/types/models";
import { getCachedAllowPublicRegistration } from "@/utils/systemSettingsCache";

const router = useRouter();
const route = useRoute();
const formRef = ref<FormInstance>();
const loading = ref(false);
const loginError = ref("");
const allowPublicRegistration = ref(getCachedAllowPublicRegistration());
const form = reactive<UserLoginPayload>({
  username: "",
  password: "",
});

const rules: FormRules = {
  username: [{ required: true, message: "请输入用户名", trigger: "blur" }],
  password: [
    { required: true, message: "请输入密码", trigger: "blur" },
  ],
};

async function handleLogin() {
  if (loading.value) return;
  loginError.value = "";
  loading.value = true;
  try {
    if (!form.username.trim() || !form.password) {
      loginError.value = "请填写用户名和密码后再登录。";
      return;
    }
    const valid = await formRef.value?.validate().catch(() => false);
    if (!valid) {
      loginError.value = "请填写用户名和密码后再登录。";
      return;
    }
    const token = await loginUser(form, { skipErrorMessage: true });
    setStoredToken(token.access_token);
    ElMessage.success("登录成功");
    router.push(String(route.query.redirect || "/"));
  } catch (error) {
    loginError.value = getLoginErrorMessage(error);
  } finally {
    loading.value = false;
  }
}

onMounted(async () => {
  try {
    const settings = await getSystemSettings();
    allowPublicRegistration.value = settings.allow_public_registration;
  } catch {
    allowPublicRegistration.value = getCachedAllowPublicRegistration();
  }
});
</script>

<style scoped>
.login-auth-page {
  position: relative;
  display: flex;
  flex-direction: column;
  min-height: 100dvh;
  overflow-x: hidden;
  background:
    linear-gradient(105deg, rgba(15, 23, 42, 0.72) 0%, rgba(15, 23, 42, 0.45) 55%, rgba(15, 23, 42, 0.65) 100%),
    url("../assets/login-runner-bg.png") center / cover no-repeat,
    #0f172a;
}

.login-topbar {
  position: relative;
  z-index: 2;
  display: flex;
  align-items: center;
  height: 62px;
  padding: 0 clamp(20px, 4vw, 48px);
  background: rgba(15, 23, 42, 0.88);
  backdrop-filter: blur(8px);
  border-bottom: 1px solid rgba(255, 255, 255, 0.08);
}

.login-brand {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  color: #ffffff;
  font: italic 900 21px/1 Arial, var(--font-sans);
  letter-spacing: -0.04em;
}

.login-stage {
  position: relative;
  z-index: 1;
  flex: 1;
  display: grid;
  grid-template-columns: minmax(280px, 1fr) minmax(320px, 432px);
  align-items: center;
  gap: clamp(28px, 5vw, 72px);
  width: min(100%, 1240px);
  margin: 0 auto;
  padding: clamp(24px, 4vw, 48px) clamp(20px, 4vw, 48px);
}

.login-caption {
  align-self: end;
  max-width: 500px;
  padding-bottom: 24px;
  color: #ffffff;
  text-shadow: 0 4px 24px rgba(0, 0, 0, 0.4);
}

.login-caption span {
  display: inline-flex;
  align-items: center;
  padding: 5px 12px;
  margin-bottom: 16px;
  border: 1px solid rgba(255, 255, 255, 0.24);
  border-radius: 999px;
  background: rgba(15, 23, 42, 0.48);
  color: #e2e8f0;
  font-size: 12px;
  font-weight: 600;
  letter-spacing: 0.06em;
}

.login-caption strong {
  display: block;
  font-size: clamp(28px, 3vw, 40px);
  font-weight: 700;
  line-height: 1.24;
  letter-spacing: -0.02em;
  text-wrap: balance;
  word-break: keep-all;
}

.login-panel {
  align-self: center;
  width: 100%;
  margin: 0;
  padding: 32px 32px 28px;
  border: 1px solid var(--gl-border);
  border-radius: var(--gl-radius-lg);
  background: rgba(255, 255, 255, 0.98);
  box-shadow: 0 24px 60px rgba(15, 23, 42, 0.34);
}

.login-panel h2 {
  color: var(--gl-text-primary);
  font-size: 24px;
  font-weight: 700;
  letter-spacing: -0.02em;
}

.login-divider {
  height: 1px;
  margin: 16px 0 20px;
  background: var(--gl-border-subtle);
}

.login-panel :deep(.el-form-item__label) {
  color: var(--gl-text-primary);
  font-size: 13px;
  font-weight: 650;
}

.login-panel :deep(.el-input__wrapper) {
  border-radius: var(--gl-radius-sm);
  background: var(--gl-bg-subtle);
  box-shadow: 0 0 0 1px var(--gl-border) inset;
}

.login-panel :deep(.el-input__wrapper.is-focus) {
  background: #ffffff;
  box-shadow:
    0 0 0 1px var(--vivid) inset,
    0 0 0 3px var(--vivid-glow);
}

.login-options {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  flex-wrap: wrap;
  gap: 8px 12px;
  margin: 2px 0 20px;
  color: var(--gl-text-secondary);
  font-size: 13px;
}

.login-options span {
  color: var(--gl-text-muted);
}

.login-panel .auth-submit {
  height: 44px;
  border-radius: var(--gl-radius-sm);
  font-size: 15px;
  font-weight: 650;
}

.login-error {
  margin-bottom: 14px;
}

.login-panel .auth-switch {
  margin-top: 18px;
  color: var(--gl-text-secondary);
  font-size: 14px;
}

.login-panel .auth-switch a {
  color: var(--gl-brand);
  font-weight: 650;
  text-decoration: none;
}

.login-panel .auth-switch a:hover {
  text-decoration: underline;
}

@media (max-width: 960px) {
  .login-stage {
    grid-template-columns: 1fr;
    justify-items: center;
    padding: 24px 16px;
  }

  .login-caption {
    display: none;
  }

  .login-panel {
    max-width: 440px;
  }
}

@media (max-width: 560px) {
  .login-topbar {
    height: 54px;
    padding: 0 16px;
  }

  .login-brand {
    font-size: 20px;
  }

  .login-stage {
    padding: 16px 14px;
  }

  .login-panel {
    padding: 22px 18px 20px;
    border-radius: var(--gl-radius-md);
  }

  .login-panel h2 {
    font-size: 20px;
  }

  .login-divider {
    margin: 12px 0 16px;
  }

  .login-options {
    margin: 0 0 14px;
    font-size: 12px;
  }
}
</style>
