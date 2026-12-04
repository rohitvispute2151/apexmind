import { createRouter, createWebHistory } from "vue-router";

const router = createRouter({
  history: createWebHistory(),
  routes: [
    {
      path: "/",
      name: "dispatch",
      component: () => import("@/features/dispatch/DispatchView.vue"),
    },
    {
      path: "/jobs/:jobId",
      name: "job-telemetry",
      component: () => import("@/features/telemetry/JobTelemetryView.vue"),
      props: true,
    },
    {
      path: "/jobs/:jobId/report",
      name: "job-report",
      component: () => import("@/features/report/ReportView.vue"),
      props: true,
    },
    {
      path: "/threads/:threadId",
      name: "thread-history",
      component: () => import("@/features/history/ThreadHistoryView.vue"),
      props: true,
    },
  ],
});

export default router;
