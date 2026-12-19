export type Filters = {
  phases?: string[];
  status?: string | null;
  country?: string | null;
  nct_ids?: string[];
};

export type Citation = {
  nct_id: string;
  title: string;
  url: string;
};

export type AskResponse = {
  text: string;
  covered: boolean;
  citations: Citation[];
  filters: Filters;
  dropped?: number;
  considered?: string[];
  refused?: boolean;
};

export type AgentStep = {
  n: number;
  tool: string;
  args: Record<string, unknown>;
  results: number;
  tokens: number;
  ms: number;
  error?: string;
};

export type AgentResponse = AskResponse & {
  trace: AgentStep[];
  stopped?: string;
  tokens?: number;
};

export type EvalMetrics = Record<
  string,
  { value: number; baseline: number; delta_pp: number }
>;

export type EvalLast = {
  run_at: string;
  commit: string;
  questions: number;
  passed: boolean;
  metrics: EvalMetrics;
  note?: string;
};