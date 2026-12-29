<template>
  <main class="auth-page register-auth-page">
    <header class="register-topbar">
      <div class="register-brand">
        <AppIcon name="logo" :size="20" color="var(--vivid)" />
        <span>GaitLogic</span>
      </div>
    </header>

    <section class="register-stage">
      <div class="register-caption">
        <span>训练数据 · 个人隔离 · 长期复盘</span>
        <strong>创建账号，开始管理你的训练周期。</strong>
      </div>

      <section class="auth-panel register-panel">
        <h2>注册</h2>
        <div class="register-divider"></div>

        <el-form ref="formRef" :model="form" :rules="rules" label-position="top" @submit.prevent="handleRegister">
          <el-form-item label="用户名" prop="username">
            <el-input
              v-model.trim="form.username"
              autocomplete="username"
              placeholder="至少 3 位"
              size="large"
            />
          </el-form-item>
          <el-form-item label="昵称" prop="nickname">
            <el-input v-model.trim="form.nickname" placeholder="用于顶部显示，可留空" size="large" />
          </el-form-item>
          <el-form-item label="邮箱" prop="email">
            <el-input v-model.trim="form.email" autocomplete="email" placeholder="可选" size="large" />
          </el-form-item>
          <el-form-item label="密码" prop="password">
            <el-input
              v-model="form.password"
              autocomplete="new-password"
              placeholder="至少 8 位"
              show-password
              size="large"
              type="password"
            />
          </el-form-item>
          <el-button class="auth-submit" type="primary" :loading="loading" size="large" native-type="submit">
            注册并进入
          </el-button>
        </el-form>

        <div class="auth-switch">
          已有账号？
          <router-link to="/login">去登录</router-link>
        </div>
      </section>
    </section>

    <SiteFilingFooter variant="dark" />
  </main>
</template>

<script setup lang="ts">
import { onMounted, reactive, ref } from "vue";
import { useRouter } from "vue-router";
import type { FormInstance, FormRules } from "element-plus";
import { ElMessage } from "element-plus";
import { loginUser, registerUser, setStoredToken } from "@/api/auth";
import { getSystemSettings } from "@/api/systemSettings";
import SiteFilingFooter from "@/components/SiteFilingFooter.vue";
import { AppIcon } from "@/design-system";
import type { UserRegisterPayload } from "@/types/models";

const router = useRouter();
const formRef = ref<FormInstance>();
const loading = ref(false);
const form = reactive<UserRegisterPayload>({
  username: "",
  password: "",
  email: "",
  nickname: "",
});

const rules: FormRules = {
  username: [
    { required: true, message: "请输入用户名", trigger: "blur" },
    { min: 3, message: "用户名至少 3 位", trigger: "blur" },
  ],
  password: [
    { required: true, message: "请输入密码", trigger: "blur" },
    { min: 8, message: "密码至少 8 位", trigger: "blur" },
  ],
  email: [{ type: "email", message: "邮箱格式不正确", trigger: "blur" }],
};

async function handleRegister() {
  await formRef.value?.validate();
  loading.value = true;
  try {
    const payload = {
      ...form,
      email: form.email || null,
      nickname: form.nickname || null,
    };
    await registerUser(payload);
    const token = await loginUser({ username: form.username, password: form.password });
    setStoredToken(token.access_token);
    ElMessage.success("注册成功");
    router.push("/");
  } finally {
    loading.value = false;
  }
}

onMounted(async () => {
  const settings = await getSystemSettings();
  if (!settings.allow_public_registration) {
    ElMessage.warning("当前系统已关闭公开注册，请联系管理员创建账号。");
    router.replace("/login");
  }
});
</script>

<style scoped>
.register-auth-page {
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

.register-topbar {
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

.register-brand {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  color: #ffffff;
  font: italic 900 21px/1 Arial, var(--font-sans);
  letter-spacing: -0.04em;
}

.register-stage {
  position: relative;
  z-index: 1;
  flex: 1;
  display: grid;
  grid-template-columns: minmax(280px, 1fr) minmax(320px, 444px);
  align-items: center;
  gap: clamp(28px, 5vw, 72px);
  width: min(100%, 1240px);
  margin: 0 auto;
  padding: clamp(20px, 4vw, 42px) clamp(20px, 4vw, 48px);
}

.register-caption {
  align-self: end;
  max-width: 500px;
  padding-bottom: 24px;
  color: #ffffff;
  text-shadow: 0 4px 24px rgba(0, 0, 0, 0.4);
}

.register-caption span {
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

.register-caption strong {
  display: block;
  font-size: clamp(28px, 3vw, 40px);
  font-weight: 700;
  line-height: 1.24;
  letter-spacing: -0.02em;
  text-wrap: balance;
  word-break: keep-all;
}

.register-panel {
  align-self: center;
  width: 100%;
  margin: 0;
  padding: 28px 32px 24px;
  border: 1px solid var(--gl-border);
  border-radius: var(--gl-radius-lg);
  background: rgba(255, 255, 255, 0.98);
  box-shadow: 0 24px 60px rgba(15, 23, 42, 0.34);
}

.register-panel h2 {
  color: var(--gl-text-primary);
  font-size: 24px;
  font-weight: 700;
  letter-spacing: -0.02em;
}

.register-divider {
  height: 1px;
  margin: 14px 0 18px;
  background: var(--gl-border-subtle);
}

.register-panel :deep(.el-form-item) {
  margin-bottom: 14px;
}

.register-panel :deep(.el-form-item__label) {
  color: var(--gl-text-primary);
  font-size: 13px;
  font-weight: 650;
}

.register-panel :deep(.el-input__wrapper) {
  border-radius: var(--gl-radius-sm);
  background: var(--gl-bg-subtle);
  box-shadow: 0 0 0 1px var(--gl-border) inset;
}

.register-panel :deep(.el-input__wrapper.is-focus) {
  background: #ffffff;
  box-shadow:
    0 0 0 1px var(--vivid) inset,
    0 0 0 3px var(--vivid-glow);
}

.register-panel .auth-submit {
  width: 100%;
  height: 44px;
  margin-top: 6px;
  border-radius: var(--gl-radius-sm);
  font-size: 15px;
  font-weight: 650;
}

.register-panel .auth-switch {
  margin-top: 16px;
  color: var(--gl-text-secondary);
  font-size: 14px;
  text-align: center;
}

.register-panel .auth-switch a {
  color: var(--gl-brand);
  font-weight: 650;
  text-decoration: none;
}

.register-panel .auth-switch a:hover {
  text-decoration: underline;
}

@media (max-width: 960px) {
  .register-stage {
    grid-template-columns: 1fr;
    justify-items: center;
    padding: 20px 16px;
  }

  .register-caption {
    display: none;
  }

  .register-panel {
    max-width: 444px;
  }
}

@media (max-width: 560px) {
  .register-topbar {
    height: 54px;
    padding: 0 16px;
  }

  .register-brand {
    font-size: 20px;
  }

  .register-stage {
    padding: 16px 14px;
  }

  .register-panel {
    padding: 22px 18px 20px;
    border-radius: var(--gl-radius-md);
  }
}
</style>
