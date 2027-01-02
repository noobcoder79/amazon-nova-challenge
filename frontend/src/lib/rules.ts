// The rule-based analyser in the browser. It reads the same shared/rules.json as
// backend/app/services/rules.py and must give the same result for every case in shared/golden.json.
import RULES from "../../../shared/rules.json";
import type { Analysis, Category, Escalation, Priority, Risk, Sentiment, Signal } from "../types.ts";
import { STEPS } from "./intake.ts";
import { SPACE, asSentence, chars, collapse, shorten } from "./text.ts";

export const DESKS: Record<Category, string> = RULES.desks;

const NOT_PROVIDED = "not provided.";
const CLAUSE_END = /[.!?;:,\n]|(?<![a-z0-9])but(?![a-z0-9])/;
const SPACES = new RegExp(SPACE);
const LATIN = /[a-z]/g;
const OTHER_SCRIPT = /[\u0370-\u1fff\u3040-\ud7ff]/g;

const patterns = new Map<string, RegExp>();

/** `refund*` also matches refunds and refunded. Without a star only the whole word matches. */
function pattern(phrase: string): RegExp {
  let compiled = patterns.get(phrase);
  if (!compiled) {
    const words = phrase.split(" ").map((word) => {
      const stem = word.replace(/\*+$/, "").replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
      return word.endsWith("*") ? `${stem}[a-z]*` : stem;
    });
    compiled = new RegExp(`(?<![a-z0-9])${words.join(SPACE)}(?![a-z0-9])`, "g");
    patterns.set(phrase, compiled);
  }
  return compiled;
}

/** True for "no legal threat", false for "if this is not solved they will cancel". */
function isNegated(text: string, start: number): boolean {
  const words = text.slice(0, start).split(CLAUSE_END).at(-1)!.split(SPACES).filter(Boolean);
  if (words.some((word) => RULES.condition_words.includes(word))) return false;
  return words.slice(-3).some((word) => RULES.negation_words.includes(word));
}

function find(phrases: string[], text: string, negation = true): string[] {
  const found: string[] = [];
  for (const phrase of phrases) {
    for (const match of text.matchAll(pattern(phrase))) {
      const word = collapse(match[0]);
      if (!found.includes(word) && !(negation && isNegated(text, match.index))) found.push(word);
    }
  }
  return found;
}

/** Split a brief from the interview into its answers. Free text gives an empty map. */
function readSections(transcript: string): Map<string, string> {
  const sections = new Map<string, string>();
  let current = "";
  for (let line of transcript.split("\n")) {
    const step = STEPS.find((item) => line.startsWith(`${item.brief_label}:`));
    if (step) {
      current = step.key;
      line = line.slice(step.brief_label.length + 1);
    }
    sections.set(current, collapse(`${sections.get(current) ?? ""} ${line}`));
  }
  const known = new Map([...sections].filter(([, text]) => text && text.toLowerCase() !== NOT_PROVIDED));
  return known.has("issue_summary") ? known : new Map();
}

function normalise(raw: string): string {
  let text = raw.toLowerCase().replaceAll("\u2019", "'");
  for (const phrase of RULES.ignore_phrases) text = text.replace(pattern(phrase), " ");
  return text;
}

function pickCategory(text: string): { category: Category; matched: string[] } {
  for (const rule of RULES.category) {
    const matched = find(rule.words, text, false);
    if (matched.length) return { category: rule.value as Category, matched };
  }
  return { category: "other", matched: [] };
}

function describeImpact(answer: string): string {
  if (!answer) return RULES.text.impact_missing;
  // The field needs 5 characters, so "No." gets a few words around it.
  return chars(answer).length >= 5 ? shorten(answer, 500) : RULES.text.impact_short.replace("{answer}", () => answer);
}

function summarise(sections: Map<string, string>, transcript: string): string {
  if (!sections.size) return shorten(transcript, 600);
  const parts = [asSentence(sections.get("issue_summary")!)];
  for (const [key, label] of [["customer_impact", "Impact"], ["urgency", "Urgency"], ["desired_resolution", "Wants"]]) {
    const text = sections.get(key);
    if (text) parts.push(`${label}: ${asSentence(text)}`);
  }
  const summary = shorten(parts.join(" "), 1200);
  // A summary needs 10 characters. An answer like "Bug" alone is too short, so show the whole brief.
  return chars(summary).length >= 10 ? summary : shorten(transcript, 600);
}

export function analyzeWithRules(transcript: string): Analysis {
  const sections = readSections(transcript);
  const labelled = sections.size > 0;
  const body = labelled ? [...sections.values()].join("\n") : transcript;
  const text = normalise(body);
  const signals: Signal[] = [];
  const note = (field: string, value: string, matched: string[]) => {
    if (matched.length) signals.push({ field, value, matched });
  };

  // What the customer reports and wants says more about the category than, say, an invoice number.
  const core = ["issue_summary", "desired_resolution"].map((key) => sections.get(key) ?? "").join("\n");
  let picked = pickCategory(normalise(core));
  if (!picked.matched.length) picked = pickCategory(text);
  const { category } = picked;
  note("category", category, picked.matched);

  let priority: Priority = "medium";
  let priorityWords: string[] = [];
  for (const level of ["critical", "high", "low"] as const) {
    const matched = find(RULES.priority[level], text, level !== "low");
    if (matched.length) {
      priority = level;
      priorityWords = matched;
      note("priority", level, matched);
      break;
    }
  }

  let sentiment: Sentiment = "neutral";
  let sentimentWords: string[] = [];
  for (const tone of ["negative", "positive"] as const) {
    const matched = find(RULES.sentiment[tone], text);
    if (matched.length) {
      sentiment = tone;
      sentimentWords = matched;
      note("sentiment", tone, matched);
      break;
    }
  }

  // "Not refunded yet" is still about a refund. Refusals such as "not want a refund" are ignore_phrases.
  const duplicateCharge = find(RULES.duplicate_charge, text);
  const refundWords = [...find(RULES.refund, text, false), ...duplicateCharge];
  note("refund_requested", "yes", refundWords);
  const refundRequested = refundWords.length > 0;

  const orElse = (words: string[], other: string[]) => (words.length ? words : other);

  // A critical priority also needs a manager and is urgent. Then the same words are the reason.
  const criticalWords = priority === "critical" ? priorityWords : [];
  const managerWords = orElse(find(RULES.manager_review, text), criticalWords);
  note("requires_manager_review", "yes", managerWords);
  const managerReview = managerWords.length > 0;

  let escalation: Escalation = "none";
  if (priority === "critical") escalation = "incident";
  else if (priority === "high" && (category === "technical" || category === "account")) escalation = "specialist";
  else if (priority === "high" || managerReview) escalation = "supervisor";

  // "Today" is a deadline in the urgency answer, but only a date in the timeline answer.
  const deadlineText = labelled ? normalise(sections.get("urgency") ?? "") : text;
  const deadlineWords = orElse(find(RULES.sla_high, deadlineText), criticalWords);
  note("sla_risk", "high", deadlineWords);
  let slaRisk: Risk = priority === "low" ? "low" : "medium";
  if (deadlineWords.length) slaRisk = "high";

  let churnRisk: Risk = "low";
  for (const level of ["high", "medium"] as const) {
    const matched = find(RULES.churn[level], text);
    if (matched.length) {
      churnRisk = level;
      note("churn_risk", level, matched);
      break;
    }
  }
  if (churnRisk === "low" && sentiment === "negative") {
    churnRisk = "medium";
    note("churn_risk", "medium", sentimentWords);
  }

  let path: keyof typeof RULES.resolution_path = refundRequested ? "refund" : category;
  if (duplicateCharge.length) path = "duplicate_charge";
  if (escalation === "incident") path = "incident";

  const desk = DESKS[category];
  const actions = [RULES.text.send_to.replace("{desk}", desk), ...RULES.next_actions[category]];
  if (managerReview) actions.push(RULES.text.manager_action);

  const warnings: string[] = [];
  const count = (what: RegExp) => text.match(what)?.length ?? 0;
  if (count(OTHER_SCRIPT) > count(LATIN)) warnings.push(RULES.warnings.not_english);
  else if (category === "other") warnings.push(RULES.warnings.no_match.replace("{desk}", desk));

  const impact = sections.get("customer_impact") ?? "";
  return {
    draft: {
      title: `${RULES.title_prefix[category]}: ${shorten(sections.get("issue_summary") ?? body, 80)}`,
      summary: summarise(sections, transcript),
      category,
      priority,
      sentiment,
      route_to: desk,
      escalation_level: escalation,
      sla_risk: slaRisk,
      churn_risk: churnRisk,
      requires_manager_review: managerReview,
      refund_requested: refundRequested,
      customer_impact: describeImpact(impact),
      resolution_path: RULES.resolution_path[path],
      next_actions: actions,
      suggested_reply: RULES.text.reply.replace("{desk}", desk),
    },
    source: "rules",
    confidence: null,
    signals,
    warnings,
  };
}
