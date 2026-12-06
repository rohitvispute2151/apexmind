import { defineStore } from "pinia";
import { computed, ref } from "vue";
import {
  fetchCurrentUser,
  loginAccount,
  logoutAccount,
  refreshAuthSession,
  signupAccount,
} from "@/api/authApi";
import { setAuthLifecycleHandlers, setCsrfToken } from "@/api/client";
import type { LoginRequest, SignupRequest, UserPublic } from "@/api/schemas";

export type AuthStatus = "idle" | "loading" | "authenticated" | "unauthenticated";

export const useAuthStore = defineStore("auth", () => {
  const user = ref<UserPublic | null>(null);
  const status = ref<AuthStatus>("idle");
  const initialized = ref(false);
  let initPromise: Promise<void> | null = null;
  let onExpiredCallback: (() => void) | null = null;

  const isAuthenticated = computed(() => user.value !== null);

  function clearSession(): void {
    user.value = null;
    status.value = "unauthenticated";
    initialized.value = true;
    setCsrfToken(null);
  }

  function registerSessionExpiredRedirect(cb: () => void): void {
    onExpiredCallback = cb;
  }

  async function trySilentRefresh(): Promise<boolean> {
    try {
      const refreshed = await refreshAuthSession();
      user.value = refreshed.user;
      status.value = "authenticated";
      initialized.value = true;
      return true;
    } catch {
      clearSession();
      return false;
    }
  }

  setAuthLifecycleHandlers({
    onRefresh: trySilentRefresh,
    onSessionExpired: () => {
      clearSession();
      onExpiredCallback?.();
    },
  });

  async function initialize(): Promise<void> {
    if (initialized.value) return;
    if (initPromise) return initPromise;

    status.value = "loading";
    initPromise = (async () => {
      try {
        const me = await fetchCurrentUser();
        user.value = me;
        status.value = "authenticated";
      } catch {
        clearSession();
      } finally {
        initialized.value = true;
        initPromise = null;
      }
    })();

    return initPromise;
  }

  async function signup(payload: SignupRequest): Promise<UserPublic> {
    status.value = "loading";
    try {
      const res = await signupAccount(payload);
      user.value = res.user;
      status.value = "authenticated";
      initialized.value = true;
      return res.user;
    } catch (err) {
      status.value = user.value ? "authenticated" : "unauthenticated";
      throw err;
    }
  }

  async function login(payload: LoginRequest): Promise<UserPublic> {
    status.value = "loading";
    try {
      const res = await loginAccount(payload);
      user.value = res.user;
      status.value = "authenticated";
      initialized.value = true;
      return res.user;
    } catch (err) {
      status.value = user.value ? "authenticated" : "unauthenticated";
      throw err;
    }
  }

  async function logout(): Promise<void> {
    try {
      await logoutAccount();
    } catch {
      // Clear client state even if server logout call failed
    } finally {
      clearSession();
    }
  }

  return {
    user,
    status,
    initialized,
    isAuthenticated,
    initialize,
    signup,
    login,
    logout,
    trySilentRefresh,
    clearSession,
    registerSessionExpiredRedirect,
  };
});
