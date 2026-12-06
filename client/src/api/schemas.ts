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

export const UserPublicSchema = z.object({
  id: z.string().uuid(),
  email: z.string().email(),
  username: z.string(),
  name: z.string(),
  is_active: z.boolean(),
  created_at: z.string(),
  last_login_at: z.string().nullable().optional(),
});

export type UserPublic = z.infer<typeof UserPublicSchema>;

export const SignupRequestSchema = z.object({
  email: z.string().email(),
  username: z.string().min(3).max(32),
  name: z.string().min(1).max(120),
  password: z.string().min(10).max(128),
});

export type SignupRequest = z.infer<typeof SignupRequestSchema>;

export const LoginRequestSchema = z.object({
  identifier: z.string().min(1).max(320),
  password: z.string().min(1).max(128),
});

export type LoginRequest = z.infer<typeof LoginRequestSchema>;

export const AuthSessionResponseSchema = z.object({
  user: UserPublicSchema,
  access_token_expires_in: z.number().int(),
  csrf_token: z.string(),
});

export type AuthSessionResponse = z.infer<typeof AuthSessionResponseSchema>;

export const RefreshSessionResponseSchema = AuthSessionResponseSchema;
export type RefreshSessionResponse = AuthSessionResponse;

export const LogoutResponseSchema = z.object({
  logged_out: z.boolean().default(true),
});

export type LogoutResponse = z.infer<typeof LogoutResponseSchema>;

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

export const VisualKPIsSchema = z.object({
  session_key: z.number().int().nullable().optional(),
  season: z.number().int().nullable().optional(),
  grand_prix: z.string().nullable().optional(),
  total_laps: z.number().int().nullable().optional(),
  total_pit_stops: z.number().int().default(0),
  verified_claims_count: z.number().int().default(0),
  unsupported_claims_count: z.number().int().default(0),
  confidence_label: z.string().default("insufficient_evidence"),
  best_lap_driver: z.string().nullable().optional(),
  best_lap_s: z.number().nullable().optional(),
});

export const VisualPitStopSchema = z.object({
  driver_code: z.string(),
  driver_number: z.number().int().nullable().optional(),
  team: z.string(),
  lap: z.number().int(),
  duration_s: z.number().nullable().optional(),
  evidence_id: z.number().int().nullable().optional(),
});

export const VisualStintSchema = z.object({
  driver_code: z.string(),
  driver_number: z.number().int().nullable().optional(),
  team: z.string(),
  stint_no: z.number().int().min(1),
  compound: z.string(),
  lap_start: z.number().int().min(1),
  lap_end: z.number().int().min(1),
  lap_count: z.number().int().min(1),
  clean_avg_s: z.number().nullable().optional(),
  clean_lap_count: z.number().int().default(0),
  late_minus_early_s: z.number().nullable().optional(),
  degradation_flag: z
    .enum(["possible_degradation", "no_clear_signal", "insufficient_laps"])
    .default("no_clear_signal"),
  evidence_id: z.number().int().nullable().optional(),
});

export const VisualBestLapSchema = z.object({
  driver: z.string(),
  team: z.string(),
  lap: z.number().int().nullable().optional(),
  time_s: z.number(),
  laps_completed: z.number().int().nullable().optional(),
});

export const VisualTeamDerivedSchema = z.object({
  team: z.string(),
  drivers: z.array(z.string()).default([]),
  first_stop_lap: z.number().int().nullable().optional(),
  mean_first_stint_laps: z.number().nullable().optional(),
  pit_stop_count: z.number().int().default(0),
  mean_pit_duration_s: z.number().nullable().optional(),
  compound_clean_avg_s: z.record(z.number()).default({}),
});

export const VisualDerivedComparisonsSchema = z.object({
  teams: z.array(VisualTeamDerivedSchema).default([]),
  first_stop_gap_laps: z.number().int().nullable().optional(),
  first_stop_leader_team: z.string().nullable().optional(),
  fastest_team_pit_avg_s: z.record(z.number()).default({}),
});

export const VisualEventSchema = z.object({
  lap: z.number().int().nullable().optional(),
  category: z.string(),
  summary: z.string(),
  evidence_id: z.number().int().nullable().optional(),
});

export const VisualAnswerablePartSchema = z.object({
  question_part: z.string(),
  covered: z.boolean(),
  reason: z.string(),
});

export const VisualResultEntrySchema = z.object({
  position: z.number().int().nullable().optional(),
  driver_code: z.string(),
  driver_number: z.number().int(),
  team: z.string(),
  duration: z
    .union([z.number(), z.array(z.number().nullable())])
    .nullable()
    .optional(),
  gap_to_leader: z
    .union([
      z.number(),
      z.string(),
      z.array(z.union([z.number(), z.string()]).nullable()),
    ])
    .nullable()
    .optional(),
  number_of_laps: z.number().int().nullable().optional(),
  status_flag: z.string().default("FINISHED"),
  evidence_id: z.number().int().nullable().optional(),
});

export const VisualFactsPackSchema = z.object({
  kpis: VisualKPIsSchema,
  pit_stops: z.array(VisualPitStopSchema).default([]),
  stints: z.array(VisualStintSchema).default([]),
  best_laps: z.array(VisualBestLapSchema).default([]),
  results: z.array(VisualResultEntrySchema).default([]),
  derived: VisualDerivedComparisonsSchema.default({}),
  events: z.array(VisualEventSchema).default([]),
  data_quality_flags: z.array(z.string()).default([]),
  answerable_parts: z.array(VisualAnswerablePartSchema).default([]),
});

export const EvidencedSchema = z.object({
  text: z.string(),
  evidence_ids: z.array(z.number().int()).min(1),
});

export const TakeawaySchema = EvidencedSchema.extend({
  title: z.string(),
  severity: z.enum(["decisive", "significant", "minor", "info"]),
  favours: z.string().nullable().optional(),
});

export const MomentSchema = EvidencedSchema.extend({
  lap: z.number().int().nullable().optional(),
  title: z.string(),
  rank: z.number().int().min(1),
});

export const StintInsightSchema = EvidencedSchema.extend({
  driver_code: z.string(),
  stint_no: z.number().int().min(1),
});

export const VisualNarrativeSchema = z.object({
  verdict_headline: z.string(),
  verdict_summary: z.string(),
  takeaways: z.array(TakeawaySchema),
  team_comparison: EvidencedSchema,
  tyre_insights: z.array(StintInsightSchema).default([]),
  decisive_moments: z.array(MomentSchema).default([]),
  unanswered: z.array(z.string()).default([]),
  data_quality_notes: z.array(z.string()).default([]),
  follow_up_questions: z.array(z.string()),
});

export const GroundingSummarySchema = z.object({
  passed: z.boolean(),
  issues: z.array(z.string()).default([]),
});

export const VisualReportSchema = z.object({
  schema_version: z.literal(1).default(1),
  status: z.enum(["ready", "fallback"]),
  fallback_reason: z.string().nullable().optional(),
  generated_at: z.string(),
  model: z.string().nullable().optional(),
  facts: VisualFactsPackSchema,
  narrative: VisualNarrativeSchema.nullable().optional(),
  grounding: GroundingSummarySchema,
});

export type VisualStint = z.infer<typeof VisualStintSchema>;
export type VisualPitStop = z.infer<typeof VisualPitStopSchema>;
export type VisualEvent = z.infer<typeof VisualEventSchema>;
export type VisualResultEntry = z.infer<typeof VisualResultEntrySchema>;
export type VisualTeamDerived = z.infer<typeof VisualTeamDerivedSchema>;
export type VisualFactsPack = z.infer<typeof VisualFactsPackSchema>;
export type Takeaway = z.infer<typeof TakeawaySchema>;
export type Moment = z.infer<typeof MomentSchema>;
export type StintInsight = z.infer<typeof StintInsightSchema>;
export type VisualNarrative = z.infer<typeof VisualNarrativeSchema>;
export type VisualReport = z.infer<typeof VisualReportSchema>;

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
    visual_report: VisualReportSchema.nullable().optional(),
  })
  .passthrough();

export type ReportData = z.infer<typeof ReportDataSchema>;

export const ResearchReportResponseSchema = z.object({
  id: z.string().uuid(),
  job_id: z.string().uuid(),
  title: z.string(),
  executive_summary: z.string().nullable().optional(),
  report_data: ReportDataSchema,
  visual_report: VisualReportSchema.nullable().optional(),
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
