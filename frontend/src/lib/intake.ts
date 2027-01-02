// The scripted interview, as in backend/app/services/intake_service.py.
import questions from "../../../shared/questions.json";
import type { Answers, IntakeStepResult, Question } from "../types.ts";
import { asSentence, chars, collapse } from "./text.ts";

export const STEPS = questions;
// Only the issue needs a few words. "No" or "7" is a complete answer to the other questions.
const MIN_ISSUE = 3;
export const MAX_ANSWER = 1000;

export function scriptedQuestion(key: string): Question | null {
  const step = STEPS.find((item) => item.key === key);
  if (!step) return null;
  return { key, label: step.label, prompt: step.prompt, help_text: step.help_text, source: "script" };
}

export function isAnswered(key: string, answer: string | undefined): boolean {
  return chars(collapse(answer ?? "")).length >= (key === "issue_summary" ? MIN_ISSUE : 1);
}

export function buildBrief(answers: Answers): string {
  return STEPS.map((s) => `${s.brief_label}: ${asSentence(answers[s.key] ?? "Not provided")}`).join("\n");
}

export function nextStep(answers: Answers): IntakeStepResult {
  const clean: Answers = {};
  for (const step of STEPS) {
    if (isAnswered(step.key, answers[step.key])) clean[step.key] = collapse(answers[step.key]);
  }
  const missing = STEPS.filter((step) => !(step.key in clean)).map((step) => step.key);
  return {
    answers: Object.entries(clean).map(([key, answer]) => ({ key, answer })),
    next_question: missing.length ? scriptedQuestion(missing[0]) : null,
    is_complete: missing.length === 0,
    transcript: missing.length ? null : buildBrief(clean),
    missing,
  };
}
