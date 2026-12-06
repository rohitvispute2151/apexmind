<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import { RouterLink, useRoute, useRouter } from "vue-router";
import { toDisplayError } from "@/api/client";
import { resolveSafeRedirect } from "@/router";
import { useAuthStore } from "@/stores/authStore";

const route = useRoute();
const router = useRouter();
const authStore = useAuthStore();

const identifierInputRef = ref<HTMLInputElement | null>(null);
const identifier = ref("");
const password = ref("");
const showPassword = ref(false);
const touchedIdentifier = ref(false);
const touchedPassword = ref(false);
const serverError = ref<string | null>(null);
const submitting = ref(false);

onMounted(() => {
  identifierInputRef.value?.focus();
});

const redirectTarget = computed(() =>
  resolveSafeRedirect(route.query.redirect)
);

const signupLink = computed(() => ({
  name: "signup",
  query: redirectTarget.value !== "/" ? { redirect: redirectTarget.value } : undefined,
}));

const identifierError = computed(() => {
  if (!touchedIdentifier.value) return null;
  return identifier.value.trim() ? null : "Enter your username or email address.";
});

const passwordError = computed(() => {
  if (!touchedPassword.value) return null;
  return password.value ? null : "Enter your password.";
});

async function handleSubmit(): Promise<void> {
  touchedIdentifier.value = true;
  touchedPassword.value = true;
  serverError.value = null;

  if (identifierError.value || passwordError.value) {
    return;
  }

  submitting.value = true;
  try {
    await authStore.login({
      identifier: identifier.value.trim(),
      password: password.value,
    });
    await router.push(redirectTarget.value);
  } catch (err) {
    serverError.value =
      toDisplayError(err) ?? "Invalid credentials. Please try again.";
  } finally {
    submitting.value = false;
  }
}
</script>

<template>
  <section class="auth-stage" aria-label="Sign in to ApexMind">
    <div class="auth-card hud-panel">
      <div class="auth-head">
        <span class="auth-kicker tabular-nums">PIT-WALL ACCESS // SIGN IN</span>
        <h1 class="auth-title">Sign In</h1>
        <p class="auth-sub">
          Access your strategy research runs, threads, and evidence dossiers.
        </p>
      </div>

      <form class="auth-form" novalidate @submit.prevent="handleSubmit">
        <div class="field-group">
          <label for="login-identifier" class="field-label">Username or Email</label>
          <input
            id="login-identifier"
            ref="identifierInputRef"
            v-model="identifier"
            type="text"
            autocomplete="username"
            autofocus
            required
            class="auth-input"
            :class="{ 'has-error': Boolean(identifierError) }"
            :aria-invalid="Boolean(identifierError)"
            :aria-describedby="identifierError ? 'login-identifier-error' : undefined"
            placeholder="engineer or driver@team.com"
            @blur="touchedIdentifier = true"
          />
          <p
            v-if="identifierError"
            id="login-identifier-error"
            class="field-error"
            role="alert"
          >
            {{ identifierError }}
          </p>
        </div>

        <div class="field-group">
          <label for="login-password" class="field-label">Password</label>
          <div class="password-wrap">
            <input
              id="login-password"
              v-model="password"
              :type="showPassword ? 'text' : 'password'"
              autocomplete="current-password"
              required
              class="auth-input password-input"
              :class="{ 'has-error': Boolean(passwordError) }"
              :aria-invalid="Boolean(passwordError)"
              :aria-describedby="passwordError ? 'login-password-error' : undefined"
              placeholder="Enter your password"
              @blur="touchedPassword = true"
            />
            <button
              type="button"
              class="pw-toggle"
              :aria-label="showPassword ? 'Hide password' : 'Show password'"
              :aria-pressed="showPassword"
              @click="showPassword = !showPassword"
            >
              <svg v-if="showPassword" viewBox="0 0 16 16" width="15" height="15" aria-hidden="true">
                <path
                  d="M2.2 2.2 13.8 13.8M6.6 6.7A2 2 0 0 0 9.3 9.4M4.3 4.6C2.9 5.6 1.9 7 1.5 8c1 2.3 3.6 4.2 6.5 4.2 1.2 0 2.3-.3 3.3-.9M8.3 3.8c2.8.1 5.2 1.9 6.2 4.2-.4.9-1 1.7-1.7 2.4"
                  fill="none"
                  stroke="currentColor"
                  stroke-width="1.4"
                  stroke-linecap="round"
                  stroke-linejoin="round"
                />
              </svg>
              <svg v-else viewBox="0 0 16 16" width="15" height="15" aria-hidden="true">
                <path
                  d="M1.5 8C2.5 5.6 5.1 3.8 8 3.8s5.5 1.8 6.5 4.2c-1 2.4-3.6 4.2-6.5 4.2S2.5 10.4 1.5 8Z"
                  fill="none"
                  stroke="currentColor"
                  stroke-width="1.4"
                />
                <circle cx="8" cy="8" r="2" fill="none" stroke="currentColor" stroke-width="1.4" />
              </svg>
            </button>
          </div>
          <p
            v-if="passwordError"
            id="login-password-error"
            class="field-error"
            role="alert"
          >
            {{ passwordError }}
          </p>
        </div>

        <p v-if="serverError" class="auth-error" role="alert">
          {{ serverError }}
        </p>

        <button type="submit" class="btn btn-live auth-submit" :disabled="submitting">
          {{ submitting ? "Signing in…" : "Sign In" }}
        </button>
      </form>

      <footer class="auth-foot">
        <span>Need an account?</span>
        <RouterLink :to="signupLink" class="auth-link">Create an account</RouterLink>
      </footer>
    </div>
  </section>
</template>

<style scoped>
.auth-stage {
  flex: 1;
  min-height: calc(100vh - var(--header-height));
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  padding: var(--space-6) var(--space-4);
}

.auth-card {
  width: 100%;
  max-width: var(--auth-card-width);
  margin: auto;
  padding: var(--space-6);
  border-radius: var(--radius-md);
  display: grid;
  gap: var(--space-4);
  box-shadow: var(--shadow-panel);
}

.auth-head {
  display: grid;
  gap: var(--space-1);
}

.auth-kicker {
  font-size: var(--text-2xs);
  font-weight: 700;
  letter-spacing: 0.08em;
  color: var(--accent-live);
}

.auth-title {
  margin: 0;
  font-size: var(--text-2xl);
  line-height: 1.15;
}

.auth-sub {
  margin: 0;
  font-size: var(--text-xs);
  color: var(--text-secondary);
}

.auth-form {
  display: grid;
  gap: var(--space-3);
}

.field-group {
  display: grid;
  gap: 0.35rem;
}

.field-label {
  font-size: var(--text-xs);
  font-weight: 600;
  color: var(--text-secondary);
}

.auth-input {
  width: 100%;
  padding: 0.55rem 0.75rem;
  border-radius: var(--radius-sm);
  border: 1px solid var(--border-strong);
  background: var(--bg-canvas);
  color: var(--text-primary);
  font-family: var(--font-display);
  font-size: var(--text-sm);
}

.auth-input::placeholder {
  color: var(--text-muted);
}

.auth-input:focus {
  outline: none;
  border-color: var(--border-luminous);
}

.auth-input.has-error {
  border-color: var(--sector-red);
}

.password-wrap {
  position: relative;
  display: flex;
  align-items: center;
}

.password-input {
  padding-right: 2.4rem;
}

.pw-toggle {
  position: absolute;
  right: 0.4rem;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 28px;
  height: 28px;
  border: 0;
  border-radius: var(--radius-xs);
  background: transparent;
  color: var(--text-muted);
  cursor: pointer;
}

.pw-toggle:hover {
  color: var(--text-primary);
}

.field-error {
  margin: 0;
  font-size: var(--text-xs);
  font-weight: 600;
  color: var(--sector-red);
}

.auth-error {
  margin: 0;
  padding: 0.45rem 0.65rem;
  border-radius: var(--radius-xs);
  border: 1px solid var(--sector-red);
  background: var(--sector-red-bg);
  color: var(--sector-red);
  font-size: var(--text-xs);
  font-weight: 600;
}

.auth-submit {
  width: 100%;
  margin-top: var(--space-1);
}

.auth-foot {
  display: flex;
  justify-content: center;
  gap: var(--space-2);
  padding-top: var(--space-3);
  border-top: 1px solid var(--border-hairline);
  font-size: var(--text-xs);
  color: var(--text-secondary);
}

.auth-link {
  font-weight: 600;
}
</style>
