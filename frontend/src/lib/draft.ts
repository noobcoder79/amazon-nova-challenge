import type { TicketDraft } from "../types.ts";
import { chars } from "./text.ts";

/** The same limits as TicketDraft in backend/app/schemas.py. */
const LIMITS = {
  title: { label: "Title", min: 5, max: 120 },
  summary: { label: "Summary", min: 10, max: 2000 },
  customer_impact: { label: "Customer impact", min: 5, max: 500 },
  resolution_path: { label: "Resolution path", min: 5, max: 280 },
  suggested_reply: { label: "Suggested reply", min: 5, max: 1200 },
} as const;

export type TextField = keyof typeof LIMITS;
export const TEXT_FIELDS = Object.keys(LIMITS) as TextField[];
export const MAX_ACTIONS = 6;
const MAX_ACTION = 300;

export const parseActions = (text: string): string[] => text.split("\n").map((s) => s.trim()).filter(Boolean);

/** Returns the draft ready to save, or one message per problem. */
export function finishDraft(draft: TicketDraft, actionsText: string): { draft: TicketDraft; problems: string[] } {
  const done = { ...draft, next_actions: parseActions(actionsText) };
  const problems: string[] = [];
  for (const field of TEXT_FIELDS) {
    done[field] = done[field].trim();
    const { label, min, max } = LIMITS[field];
    const length = chars(done[field]).length;
    if (length < min) problems.push(`${label} needs at least ${min} characters.`);
    if (length > max) problems.push(`${label} is too long: ${length} of ${max} characters.`);
  }
  if (done.next_actions.length > MAX_ACTIONS) problems.push(`Next actions can have at most ${MAX_ACTIONS} lines.`);
  if (done.next_actions.some((action) => chars(action).length > MAX_ACTION)) {
    problems.push(`Each next action can have at most ${MAX_ACTION} characters.`);
  }
  return { draft: done, problems };
}
