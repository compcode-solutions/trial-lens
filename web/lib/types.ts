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
  filters?: Filters;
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

export type EvalLast = {
  writer: string;
  embedder: string;
  records: number;
  data_date: string;
  questions: number;
  scores: { citation_precision: number; answer_supported: number; refusal_correct: number };
  p95_ms: number;
  cost_per_answer: { usd: number; paise: number } | null;
  rows: { id: string; right: boolean }[];
};
