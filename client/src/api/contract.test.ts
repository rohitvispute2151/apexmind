import { describe, expect, it } from "vitest";
import openapi from "../../openapi.json";
import captured from "../../fixtures/captured_responses.json";
import {
  ApiErrorDetailSchema,
  HealthResponseSchema,
  ResearchCreateResponseSchema,
  ResearchReportResponseSchema,
  ResearchResumeResponseSchema,
  ResearchStatusResponseSchema,
  SeasonRacesResponseSchema,
  ThreadHistoryResponseSchema,
} from "./schemas";

describe("Backend OpenAPI & Live Response Contract", () => {
  it("covers all documented OpenAPI paths", () => {
    const paths = Object.keys(openapi.paths);
    expect(paths).toEqual(
      expect.arrayContaining([
        "/health",
        "/api/v1/research",
        "/api/v1/research/{job_id}",
        "/api/v1/research/{job_id}/report",
        "/api/v1/research/{job_id}/report/markdown",
        "/api/v1/research/{job_id}/resume",
        "/api/v1/research/threads/{thread_id}/history",
        "/api/v1/research/seasons/{year}/races",
      ])
    );
  });

  it("validates captured live 2xx responses against Zod boundary schemas", () => {
    expect(HealthResponseSchema.parse(captured.health_200.body)).toEqual({
      status: "ok",
      database: "connected",
    });

    expect(
      ResearchCreateResponseSchema.parse(captured.create_research_queued_202.body)
        .status
    ).toBe("queued");

    expect(
      ResearchCreateResponseSchema.parse(
        captured.create_research_waiting_approval_202.body
      ).interrupt?.type
    ).toBe("research_approval_required");

    expect(
      ResearchStatusResponseSchema.parse(captured.job_status_completed_200.body)
        .progress
    ).toBe(100);
    expect(
      ResearchStatusResponseSchema.parse(captured.job_status_queued_200.body)
        .status
    ).toBe("queued");
    expect(
      ResearchStatusResponseSchema.parse(
        captured.job_status_waiting_approval_200.body
      ).status
    ).toBe("waiting_for_approval");
    expect(
      ResearchStatusResponseSchema.parse(captured.job_status_cancelled_200.body)
        .status
    ).toBe("cancelled");

    const report = ResearchReportResponseSchema.parse(
      captured.job_report_200.body
    );
    expect(report.report_data.supporting_evidence.length).toBe(24);

    expect(
      ResearchResumeResponseSchema.parse(captured.job_resume_rejected_202.body)
        .status
    ).toBe("cancelled");

    const history = ThreadHistoryResponseSchema.parse(
      captured.thread_history_200.body
    );
    expect(history.total).toBeGreaterThanOrEqual(1);
    expect(history.jobs.length).toBeGreaterThanOrEqual(1);

    const seasonRaces = SeasonRacesResponseSchema.parse(
      captured.season_races_2024_200.body
    );
    expect(seasonRaces.year).toBe(2024);
    expect(seasonRaces.races.length).toBe(24);
  });

  it("validates captured 404/409/422 error payloads and rejects drifted payloads", () => {
    expect(ApiErrorDetailSchema.parse(captured.job_status_404.body).detail).toContain(
      "not found"
    );
    expect(ApiErrorDetailSchema.parse(captured.job_report_409.body).detail).toContain(
      "Report not ready"
    );
    expect(ApiErrorDetailSchema.parse(captured.job_resume_409.body).detail).toContain(
      "cannot be resumed"
    );
    expect(
      Array.isArray(
        ApiErrorDetailSchema.parse(captured.create_research_422.body).detail
      )
    ).toBe(true);

    // Drift detection: unexpected status must fail loudly
    expect(() =>
      ResearchStatusResponseSchema.parse({
        ...captured.job_status_completed_200.body,
        status: "unknown_drifted_status",
      })
    ).toThrow();
  });
});
