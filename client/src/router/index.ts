import {
  createMemoryHistory,
  createRouter,
  createWebHistory,
  type Router,
  type RouterHistory,
} from "vue-router";
import { useAuthStore } from "@/stores/authStore";

export function resolveSafeRedirect(raw: unknown): string {
  if (typeof raw !== "string") return "/";
  const trimmed = raw.trim();
  if (!trimmed.startsWith("/") || trimmed.startsWith("//")) {
    return "/";
  }
  return trimmed;
}

export function createAppRouter(history?: RouterHistory): Router {
  const router = createRouter({
    history: history ?? createWebHistory(),
    routes: [
      {
        path: "/",
        name: "dispatch",
        component: () => import("@/features/dispatch/DispatchView.vue"),
        meta: { requiresAuth: false },
      },
      {
        path: "/login",
        name: "login",
        component: () => import("@/features/auth/LoginView.vue"),
        meta: { guestOnly: true },
      },
      {
        path: "/signup",
        name: "signup",
        component: () => import("@/features/auth/SignupView.vue"),
        meta: { guestOnly: true },
      },
      {
        path: "/jobs/:jobId",
        name: "job-telemetry",
        component: () => import("@/features/telemetry/JobTelemetryView.vue"),
        props: true,
        meta: { requiresAuth: true },
      },
      {
        path: "/jobs/:jobId/report",
        name: "job-report",
        component: () => import("@/features/report/ReportView.vue"),
        props: true,
        meta: { requiresAuth: true },
      },
      {
        path: "/threads/:threadId",
        name: "thread-history",
        component: () => import("@/features/history/ThreadHistoryView.vue"),
        props: true,
        meta: { requiresAuth: true },
      },
    ],
  });

  router.beforeEach(async (to) => {
    const authStore = useAuthStore();
    await authStore.initialize();

    if (to.meta.requiresAuth && !authStore.isAuthenticated) {
      return {
        name: "login",
        query: { redirect: to.fullPath },
      };
    }

    if (to.meta.guestOnly && authStore.isAuthenticated) {
      return resolveSafeRedirect(to.query.redirect);
    }

    return true;
  });

  return router;
}

export { createMemoryHistory };

const router = createAppRouter();
export default router;
