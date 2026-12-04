import { z } from "zod";

export const JobStatusSchema = z.enum([
  "queued",
  "running",
  "waiting_for_approval",
  "completed",
  "failed",
  "cancelled",
]);

export type JobStatus = z.infer<typeof JobStatusSchema>;

export const HealthResponseSchema = z.object({
  status: z.string(),
  database: z.string(),
});

export type HealthResponse = z.infer<typeof HealthResponseSchema>;

export const ResearchRequestSchema = z.object({
  query: z.string().min(3).max(4000),
  season: z.number().int().min(1950).max(2030).nullable().optional(),
  grand_prix: z.string().min(1).max(150).nullable().optional(),
  thread_id: z.string().min(1).max(255).nullable().optional(),
  idempotency_key: z.string().min(1).max(255).nullable().optional(),
  require_approval: z.boolean().default(false),
  run_sync: z.boolean().default(false),
});

export type ResearchRequest = z.input<typeof ResearchRequestSchema>;

export const InterruptPayloadSchema = z
  .object({
    type: z.string().optional(),
    thread_id: z.string().optional(),
    query: z.string().optional(),
    task_count: z.number().optional(),
    planned_tools: z.array(z.string()).optional(),
    message: z.string().optional(),
  })
  .passthrough();

export type InterruptPayload = z.infer<typeof InterruptPayloadSchema>;

export const ResearchCreateResponseSchema = z.object({
  job_id: z.string().uuid(),
  thread_id: z.string(),
  status: JobStatusSchema,
  task_id: z.string().nullable().optional(),
  interrupt: InterruptPayloadSchema.nullable().optional(),
});

export type ResearchCreateResponse = z.infer<typeof ResearchCreateResponseSchema>;

export const ResearchStatusResponseSchema = z.object({
  job_id: z.string().uuid(),
  conversation_id: z.string().uuid(),
  thread_id: z.string(),
  query: z.string(),
  season: z.number().int().nullable().optional(),
  grand_prix: z.string().nullable().optional(),
  status: JobStatusSchema,
  progress: z.number().int().min(0).max(100),
  error_message: z.string().nullable().optional(),
  retry_count: z.number().int().min(0),
  started_at: z.string().nullable().optional(),
  completed_at: z.string().nullable().optional(),
  created_at: z.string(),
  updated_at: z.string(),
});

export type ResearchStatusResponse = z.infer<typeof ResearchStatusResponseSchema>;

export const ClaimEvidenceSchema = z
  .object({
    claim: z.string(),
    analyst: z.string(),
    confidence: z.number().min(0).max(1),
    session_key: z.number().int().nullable().optional(),
    source_name: z.string().default("openf1"),
    source_endpoint: z.string(),
    supporting_data: z.record(z.unknown()).default({}),
    source_reference: z.record(z.unknown()).default({}),
    verification_note: z.string().nullable().optional(),
    verification_status: z.enum([
      "pending",
      "verified",
      "unsupported",
      "conflicting",
    ]),
  })
  .passthrough();

export type ClaimEvidence = z.infer<typeof ClaimEvidenceSchema>;

export const ReportDataSchema = z
  .object({
    title: z.string(),
    executive_summary: z.string(),
    race_context: z.string(),
    team_strategy_comparison: z.string(),
    tyre_and_stint_analysis: z.string(),
    decisive_strategic_moments: z.array(z.string()).default([]),
    supporting_evidence: z.array(ClaimEvidenceSchema).default([]),
    limitations_and_uncertainties: z.array(z.string()).default([]),
    markdown_content: z.string().optional(),
  })
  .passthrough();

export type ReportData = z.infer<typeof ReportDataSchema>;

export const ResearchReportResponseSchema = z.object({
  id: z.string().uuid(),
  job_id: z.string().uuid(),
  title: z.string(),
  executive_summary: z.string().nullable().optional(),
  report_data: ReportDataSchema,
  markdown_content: z.string().nullable().optional(),
  model_name: z.string().nullable().optional(),
  token_usage: z.record(z.unknown()).nullable().optional(),
  created_at: z.string(),
});

export type ResearchReportResponse = z.infer<typeof ResearchReportResponseSchema>;

export const ResearchResumeRequestSchema = z.object({
  approved: z.boolean().default(true),
  comment: z.string().max(1000).nullable().optional(),
  run_sync: z.boolean().default(false),
});

export type ResearchResumeRequest = z.input<typeof ResearchResumeRequestSchema>;

export const ResearchResumeResponseSchema = z.object({
  job_id: z.string().uuid(),
  thread_id: z.string(),
  status: JobStatusSchema,
  retry_count: z.number().int().min(0),
  task_id: z.string().nullable().optional(),
});

export type ResearchResumeResponse = z.infer<typeof ResearchResumeResponseSchema>;

export const GrandPrixOptionSchema = z.object({
  session_key: z.number().int(),
  meeting_key: z.number().int().nullable().optional(),
  country_name: z.string().nullable().optional(),
  location: z.string().nullable().optional(),
  circuit_short_name: z.string().nullable().optional(),
  value: z.string().min(1),
  label: z.string().min(1),
  date_start: z.string().nullable().optional(),
});

export type GrandPrixOption = z.infer<typeof GrandPrixOptionSchema>;

export const SeasonRacesResponseSchema = z.object({
  year: z.number().int(),
  races: z.array(GrandPrixOptionSchema),
});

export type SeasonRacesResponse = z.infer<typeof SeasonRacesResponseSchema>;

export const ThreadHistoryResponseSchema = z.object({
  thread_id: z.string(),
  conversation_id: z.string().uuid(),
  summary: z.string().nullable().optional(),
  total: z.number().int().min(0),
  limit: z.number().int().min(1),
  offset: z.number().int().min(0),
  jobs: z.array(ResearchStatusResponseSchema),
});

export type ThreadHistoryResponse = z.infer<typeof ThreadHistoryResponseSchema>;

export const ApiErrorDetailSchema = z.object({
  detail: z.union([
    z.string(),
    z.array(
      z
        .object({
          loc: z.array(z.union([z.string(), z.number()])).optional(),
          msg: z.string(),
          type: z.string().optional(),
        })
        .passthrough()
    ),
  ]),
});
