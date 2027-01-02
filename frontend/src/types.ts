export const CATEGORIES = ["billing", "delivery", "technical", "account", "refund", "other"] as const;
export const PRIORITIES = ["low", "medium", "high", "critical"] as const;
export const ESCALATIONS = ["none", "supervisor", "specialist", "incident"] as const;
export const RISKS = ["low", "medium", "high"] as const;
export const SENTIMENTS = ["positive", "neutral", "negative"] as const;

export type Category = (typeof CATEGORIES)[number];
export type Priority = (typeof PRIORITIES)[number];
export type Escalation = (typeof ESCALATIONS)[number];
export type Risk = (typeof RISKS)[number];
export type Sentiment = (typeof SENTIMENTS)[number];
export type Language = "en" | "hi";
export type TicketStatus = "open" | "resolved";

/** Answers by question key. */
export type Answers = Record<string, string>;

export interface Question {
  key: string;
  label: string;
  prompt: string;
  help_text: string;
  source: "nova" | "script";
}

export interface IntakeStepResult {
  answers: { key: string; answer: string }[];
  next_question: Question | null;
  is_complete: boolean;
  transcript: string | null;
  missing: string[];
}

export interface TicketDraft {
  title: string;
  summary: string;
  category: Category;
  priority: Priority;
  sentiment: Sentiment;
  route_to: string;
  escalation_level: Escalation;
  sla_risk: Risk;
  churn_risk: Risk;
  requires_manager_review: boolean;
  refund_requested: boolean;
  customer_impact: string;
  resolution_path: string;
  next_actions: string[];
  suggested_reply: string;
}

export interface Signal {
  field: string;
  value: string;
  matched: string[];
}

export interface Analysis {
  draft: TicketDraft;
  source: "nova" | "rules";
  confidence: number | null;
  signals: Signal[];
  warnings: string[];
}

export interface Ticket {
  id: string;
  created_at: string;
  status: TicketStatus;
  transcript: string;
  draft: TicketDraft;
}

export interface TicketCounts {
  open: number;
  resolved: number;
  manager_review: number;
  critical: number;
  sla_high: number;
}

export interface TicketList {
  items: Ticket[];
  counts: TicketCounts;
}

export interface EngineStatus {
  analyzer: "nova" | "rules";
  model: string | null;
}

/** What the interface needs. One version talks to the API, the other runs in the browser. */
export interface Engine {
  kind: "http" | "local";
  status(): Promise<EngineStatus>;
  nextStep(answers: Answers, language: Language): Promise<IntakeStepResult>;
  analyze(transcript: string, language: Language): Promise<Analysis>;
  createTicket(transcript: string, draft: TicketDraft): Promise<Ticket>;
  listTickets(): Promise<TicketList>;
  setStatus(id: string, status: TicketStatus): Promise<Ticket>;
  /** Only the browser version can delete everything. */
  clearTickets?(): Promise<void>;
}
