<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import { RouterLink, useRoute, useRouter } from "vue-router";
import { toDisplayError } from "@/api/client";
import { resolveSafeRedirect } from "@/router";
import { useAuthStore } from "@/stores/authStore";

const route = useRoute();
const router = useRouter();
const authStore = useAuthStore();

const emailInputRef = ref<HTMLInputElement | null>(null);
const email = ref("");
const username = ref("");
const name = ref("");
const password = ref("");
const showPassword = ref(false);

const touchedEmail = ref(false);
const touchedUsername = ref(false);
const touchedName = ref(false);
const touchedPassword = ref(false);
const serverError = ref<string | null>(null);
const submitting = ref(false);

const USERNAME_RE = /^[a-zA-Z0-9][a-zA-Z0-9._-]{2,31}$/;

onMounted(() => {
  emailInputRef.value?.focus();
});

const redirectTarget = computed(() =>
  resolveSafeRedirect(route.query.redirect)
);

const loginLink = computed(() => ({
  name: "login",
  query: redirectTarget.value !== "/" ? { redirect: redirectTarget.value } : undefined,
}));

const emailError = computed(() => {
  if (!touchedEmail.value) return null;
  const trimmed = email.value.trim();
  if (!trimmed || !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(trimmed)) {
    return "Enter a valid email address.";
  }
  return null;
});

const usernameError = computed(() => {
  if (!touchedUsername.value) return null;
  if (!USERNAME_RE.test(username.value.trim())) {
    return "Username must be 3–32 characters, start with a letter or digit, and use letters, numbers, '.', '_', or '-'.";
  }
  return null;
});

const nameError = computed(() => {
  if (!touchedName.value) return null;
  return name.value.trim() ? null : "Enter your display name.";
});

const passwordChecks = computed(() => {
  const pw = password.value;
  const trimmedUsername = username.value.trim().toLowerCase();
  const emailLocal = email.value.trim().toLowerCase().split("@")[0] ?? "";
  const lowered = pw.toLowerCase();
  const containsIdentity =
    (trimmedUsername.length >= 3 && lowered.includes(trimmedUsername)) ||
    (emailLocal.length >= 4 && lowered.includes(emailLocal));

  return [
    {
      id: "len",
      label: "At least 10 characters",
      met: pw.length >= 10,
    },
    {
      id: "letter",
      label: "Includes a letter (a–z)",
      met: /[a-zA-Z]/.test(pw),
    },
    {
      id: "digit",
      label: "Includes a number (0–9)",
      met: /\d/.test(pw),
    },
    {
      id: "distinct",
      label: "Does not include your username or email",
      met: pw.length > 0 && !containsIdentity,
    },
  ];
});

const passwordError = computed(() => {
  if (!touchedPassword.value) return null;
  const pw = password.value;
  if (pw.length < 10) return "Password must be at least 10 characters.";
  if (!(/[a-zA-Z]/.test(pw) && /\d/.test(pw))) {
    return "Password must include both letters and numbers.";
  }
  const identityCheck = passwordChecks.value.find((c) => c.id === "distinct");
  if (identityCheck && !identityCheck.met) {
    return "Password must not include your username or email.";
  }
  return null;
});

async function handleSubmit(): Promise<void> {
  touchedEmail.value = true;
  touchedUsername.value = true;
  touchedName.value = true;
  touchedPassword.value = true;
  serverError.value = null;

  if (emailError.value || usernameError.value || nameError.value || passwordError.value) {
    return;
  }

  submitting.value = true;
  try {
    await authStore.signup({
      email: email.value.trim(),
      username: username.value.trim(),
      name: name.value.trim(),
      password: password.value,
    });
    await router.push(redirectTarget.value);
  } catch (err) {
    serverError.value = toDisplayError(err) ?? "Sign-up failed. Please try again.";
  } finally {
    submitting.value = false;
  }
}
</script>

<template>
  <section class="auth-stage" aria-label="Create an ApexMind account">
    <div class="auth-card hud-panel">
      <div class="auth-head">
        <span class="auth-kicker tabular-nums">PIT-WALL ACCESS // REGISTRATION</span>
        <h1 class="auth-title">Create Account</h1>
        <p class="auth-sub">
          Register an engineer profile for private F1 strategy threads and telemetry dossiers.
        </p>
      </div>

      <form class="auth-form" novalidate @submit.prevent="handleSubmit">
        <div class="field-group">
          <label for="signup-email" class="field-label">Email</label>
          <input
            id="signup-email"
            ref="emailInputRef"
            v-model="email"
            type="email"
            autocomplete="email"
            autofocus
            required
            class="auth-input"
            :class="{ 'has-error': Boolean(emailError) }"
            :aria-invalid="Boolean(emailError)"
            :aria-describedby="emailError ? 'signup-email-error' : undefined"
            placeholder="driver@team.com"
            @blur="touchedEmail = true"
          />
          <p v-if="emailError" id="signup-email-error" class="field-error" role="alert">
            {{ emailError }}
          </p>
        </div>

        <div class="field-group">
          <label for="signup-username" class="field-label">Username</label>
          <input
            id="signup-username"
            v-model="username"
            type="text"
            autocomplete="username"
            required
            class="auth-input"
            :class="{ 'has-error': Boolean(usernameError) }"
            :aria-invalid="Boolean(usernameError)"
            :aria-describedby="usernameError ? 'signup-username-error' : 'signup-username-hint'"
            placeholder="race_engineer"
            @blur="touchedUsername = true"
          />
          <p id="signup-username-hint" class="field-hint">
            3–32 characters; letters, numbers, dots, underscores, or hyphens.
          </p>
          <p
            v-if="usernameError"
            id="signup-username-error"
            class="field-error"
            role="alert"
          >
            {{ usernameError }}
          </p>
        </div>

        <div class="field-group">
          <label for="signup-name" class="field-label">Full Name</label>
          <input
            id="signup-name"
            v-model="name"
            type="text"
            autocomplete="name"
            required
            class="auth-input"
            :class="{ 'has-error': Boolean(nameError) }"
            :aria-invalid="Boolean(nameError)"
            :aria-describedby="nameError ? 'signup-name-error' : undefined"
            placeholder="Alex Rivera"
            @blur="touchedName = true"
          />
          <p v-if="nameError" id="signup-name-error" class="field-error" role="alert">
            {{ nameError }}
          </p>
        </div>

        <div class="field-group">
          <label for="signup-password" class="field-label">Password</label>
          <div class="password-wrap">
            <input
              id="signup-password"
              v-model="password"
              :type="showPassword ? 'text' : 'password'"
              autocomplete="new-password"
              required
              class="auth-input password-input"
              :class="{ 'has-error': Boolean(passwordError) }"
              :aria-invalid="Boolean(passwordError)"
              aria-describedby="signup-password-hint signup-password-checklist signup-password-error"
              placeholder="Create a strong password"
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

          <p id="signup-password-hint" class="field-hint">
            Must be at least 10 characters with both letters and numbers.
          </p>

          <ul
            id="signup-password-checklist"
            class="pw-checklist"
            aria-label="Password requirements"
          >
            <li
              v-for="item in passwordChecks"
              :key="item.id"
              class="pw-check-item"
              :class="{ 'is-met': item.met }"
            >
              <svg viewBox="0 0 16 16" width="13" height="13" aria-hidden="true">
                <path
                  v-if="item.met"
                  d="M3.2 8.4 6.5 11.5 12.8 4.8"
                  fill="none"
                  stroke="currentColor"
                  stroke-width="1.8"
                  stroke-linecap="round"
                  stroke-linejoin="round"
                />
                <circle
                  v-else
                  cx="8"
                  cy="8"
                  r="4.2"
                  fill="none"
                  stroke="currentColor"
                  stroke-width="1.3"
                />
              </svg>
              <span>{{ item.label }}</span>
            </li>
          </ul>

          <p
            v-if="passwordError"
            id="signup-password-error"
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
          {{ submitting ? "Creating account…" : "Create Account" }}
        </button>
      </form>

      <footer class="auth-foot">
        <span>Already have an account?</span>
        <RouterLink :to="loginLink" class="auth-link">Sign in</RouterLink>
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

.field-hint {
  margin: 0;
  font-size: var(--text-xs);
  color: var(--text-muted);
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

.pw-checklist {
  list-style: none;
  margin: 0.15rem 0 0;
  padding: 0.5rem 0.65rem;
  border-radius: var(--radius-sm);
  border: 1px solid var(--border-hairline);
  background: var(--bg-row-alt);
  display: grid;
  gap: 0.25rem;
}

.pw-check-item {
  display: flex;
  align-items: center;
  gap: 0.45rem;
  font-size: var(--text-xs);
  color: var(--text-muted);
}

.pw-check-item.is-met {
  color: var(--sector-green);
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
