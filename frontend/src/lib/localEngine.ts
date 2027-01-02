import type { Engine, Ticket, TicketCounts } from "../types.ts";
import { CATEGORIES, ESCALATIONS, PRIORITIES, RISKS, SENTIMENTS } from "../types.ts";
import { nextStep } from "./intake.ts";
import { analyzeWithRules } from "./rules.ts";

export const STORAGE_KEY = "voice-escalation-copilot.tickets.v1";

type Store = Pick<Storage, "getItem" | "setItem" | "removeItem">;

const oneOf = (list: readonly string[], value: unknown) => typeof value === "string" && list.includes(value);

const isText = (value: unknown) => typeof value === "string";
const isYesNo = (value: unknown) => typeof value === "boolean";
const NOT_SAVED = "This browser did not allow saving. Its storage is full or blocked.";

function isTicket(value: unknown): value is Ticket {
  const ticket = value as Ticket | null;
  const draft = ticket?.draft;
  if (!ticket || !draft) return false;
  return (
    [ticket.id, ticket.created_at, ticket.transcript].every(isText) &&
    !Number.isNaN(Date.parse(ticket.created_at)) &&
    [draft.title, draft.summary, draft.route_to].every(isText) &&
    [draft.customer_impact, draft.resolution_path, draft.suggested_reply].every(isText) &&
    [draft.requires_manager_review, draft.refund_requested].every(isYesNo) &&
    Array.isArray(draft.next_actions) &&
    draft.next_actions.every(isText) &&
    oneOf(["open", "resolved"], ticket.status) &&
    oneOf(CATEGORIES, draft.category) &&
    oneOf(PRIORITIES, draft.priority) &&
    oneOf(SENTIMENTS, draft.sentiment) &&
    oneOf(ESCALATIONS, draft.escalation_level) &&
    oneOf(RISKS, draft.sla_risk) &&
    oneOf(RISKS, draft.churn_risk)
  );
}

export function countTickets(tickets: Ticket[]): TicketCounts {
  const open = tickets.filter((t) => t.status === "open");
  return {
    open: open.length,
    resolved: tickets.length - open.length,
    manager_review: open.filter((t) => t.draft.requires_manager_review).length,
    critical: open.filter((t) => t.draft.priority === "critical").length,
    sla_high: open.filter((t) => t.draft.sla_risk === "high").length,
  };
}

/** The demo: rules in the browser, tickets in local storage, no network. */
export function createLocalEngine(getStore: () => Store): Engine {
  /** Everything that is stored, also records from other versions, so that saving never drops them. */
  function read(): unknown[] {
    const store = getStore();
    const raw = store.getItem(STORAGE_KEY);
    if (!raw) return [];
    try {
      const data: unknown = JSON.parse(raw);
      if (Array.isArray(data)) return data;
    } catch {
      // Falls through: the text is moved to another name.
    }
    const copy = `${STORAGE_KEY}.unreadable`;
    store.setItem(store.getItem(copy) === null ? copy : `${copy}.${Date.now()}`, raw);
    store.removeItem(STORAGE_KEY);
    return [];
  }

  /** Reads, changes and saves. Nothing is saved if the old content could not be read or put aside. */
  function change(update: (items: unknown[]) => unknown[]): void {
    let items: unknown[];
    try {
      items = read();
    } catch {
      throw new Error(NOT_SAVED);
    }
    const next = update(items);
    try {
      getStore().setItem(STORAGE_KEY, JSON.stringify(next));
    } catch {
      throw new Error(NOT_SAVED);
    }
  }

  return {
    kind: "local",
    status: async () => ({ analyzer: "rules", model: null }),
    nextStep: async (answers) => nextStep(answers),
    analyze: async (transcript) => analyzeWithRules(transcript),
    async createTicket(transcript, draft) {
      const bytes = crypto.getRandomValues(new Uint8Array(4));
      const id = Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("").toUpperCase();
      const ticket: Ticket = {
        id: `TKT-${id}`,
        created_at: new Date().toISOString(),
        status: "open",
        transcript,
        draft,
      };
      change((items) => [ticket, ...items]);
      return ticket;
    },
    async listTickets() {
      let tickets: Ticket[] = [];
      try {
        tickets = read().filter(isTicket);
      } catch {
        // Blocked storage: the demo still works, and saving a ticket explains the problem.
      }
      const open = tickets.filter((t) => t.status === "open");
      const resolved = tickets.filter((t) => t.status === "resolved");
      return { items: [...open, ...resolved], counts: countTickets(tickets) };
    },
    async setStatus(id, status) {
      const ticket = read().filter(isTicket).find((item) => item.id === id);
      if (!ticket) throw new Error("There is no ticket with this number.");
      const changed = { ...ticket, status };
      change((items) => items.map((item) => (isTicket(item) && item.id === id ? changed : item)));
      return changed;
    },
    async clearTickets() {
      try {
        getStore().removeItem(STORAGE_KEY);
      } catch {
        throw new Error("This browser did not allow deleting. Its storage is blocked.");
      }
    },
  };
}
