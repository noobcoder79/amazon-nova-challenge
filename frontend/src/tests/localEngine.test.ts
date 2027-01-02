import { beforeEach, expect, it, vi } from "vitest";
import { STORAGE_KEY, createLocalEngine } from "../lib/localEngine.ts";
import { analyzeWithRules } from "../lib/rules.ts";

const engine = createLocalEngine(() => localStorage);
const OUTAGE = "A full outage, legal action was mentioned.";
const INVOICE = "The invoice is wrong.";
const add = (text: string) => engine.createTicket(text, analyzeWithRules(text).draft);

beforeEach(() => localStorage.clear());

it("keeps tickets, newest first, and counts the open ones", async () => {
  const outage = await add(OUTAGE);
  const invoice = await add(INVOICE);
  expect(outage.id).toMatch(/^TKT-[0-9A-F]{8}$/);

  const list = await createLocalEngine(() => localStorage).listTickets();
  expect(list.items.map((t) => t.id)).toEqual([invoice.id, outage.id]);
  expect(list.counts).toEqual({ open: 2, resolved: 0, manager_review: 1, critical: 1, sla_high: 1 });

  await engine.setStatus(outage.id, "resolved");
  expect((await engine.listTickets()).counts).toEqual({ open: 1, resolved: 1, manager_review: 0, critical: 0, sla_high: 0 });
});

it("reports an unknown ticket", async () => {
  await expect(engine.setStatus("TKT-NOPE", "open")).rejects.toThrow(/no ticket/);
});

it("survives unreadable storage and keeps a copy of it", async () => {
  localStorage.setItem(STORAGE_KEY, "{ broken");
  expect((await engine.listTickets()).items).toEqual([]);
  expect(localStorage.getItem(`${STORAGE_KEY}.unreadable`)).toBe("{ broken");
});

it("skips records that are not tickets", async () => {
  const good = await add(INVOICE);
  localStorage.setItem(STORAGE_KEY, JSON.stringify([null, 5, { id: "x" }, { ...good, status: "?" }, good]));
  expect((await engine.listTickets()).items.map((t) => t.id)).toEqual([good.id]);
});

it("says so when the browser refuses to save", async () => {
  const full = createLocalEngine(() => ({
    getItem: () => null,
    removeItem: () => {},
    setItem: () => {
      throw new DOMException("full", "QuotaExceededError");
    },
  }));
  await expect(full.createTicket(INVOICE, analyzeWithRules(INVOICE).draft)).rejects.toThrow(/did not allow saving/);
});

it("deletes everything on request", async () => {
  await add(INVOICE);
  await engine.clearTickets!();
  expect((await engine.listTickets()).items).toEqual([]);
});

it("works without storage until something must be saved", async () => {
  const refuse = () => {
    throw new DOMException("denied", "SecurityError");
  };
  const blocked = createLocalEngine(refuse);
  expect((await blocked.listTickets()).items).toEqual([]);
  await expect(blocked.createTicket(INVOICE, analyzeWithRules(INVOICE).draft)).rejects.toThrow(/did not allow saving/);
  await expect(blocked.clearTickets!()).rejects.toThrow(/did not allow/);
});

it("does not overwrite unreadable storage when no copy can be made", async () => {
  const data = new Map([[STORAGE_KEY, "{ broken"]]);
  const full = createLocalEngine(() => ({
    getItem: (key) => data.get(key) ?? null,
    removeItem: (key) => void data.delete(key),
    setItem: (key, value) => {
      if (key !== STORAGE_KEY) throw new DOMException("full", "QuotaExceededError");
      data.set(key, value);
    },
  }));
  expect((await full.listTickets()).items).toEqual([]);
  await expect(full.createTicket(INVOICE, analyzeWithRules(INVOICE).draft)).rejects.toThrow(/did not allow saving/);
  expect(data.get(STORAGE_KEY)).toBe("{ broken");
});

it("keeps records it cannot show when a ticket is added", async () => {
  localStorage.setItem(STORAGE_KEY, JSON.stringify([{ id: "TKT-OLD", note: "from an older version" }]));
  await add(INVOICE);
  expect(localStorage.getItem(STORAGE_KEY)).toContain("from an older version");
});

it.each([
  { sentiment: "??" },
  { requires_manager_review: "yes" },
  { refund_requested: undefined },
  { customer_impact: 5 },
  { resolution_path: null },
  { suggested_reply: {} },
  { next_actions: [{}] },
])("does not show a ticket with a wrong field: %j", async (wrong) => {
  const good = await add(INVOICE);
  localStorage.setItem(STORAGE_KEY, JSON.stringify([{ ...good, draft: { ...good.draft, ...wrong } }]));
  expect((await engine.listTickets()).items).toEqual([]);
});

it("lists open tickets before resolved ones", async () => {
  const first = await add(INVOICE);
  const second = await add(OUTAGE);
  await engine.setStatus(second.id, "resolved");
  const list = await engine.listTickets();
  expect(list.items.map((t) => t.id)).toEqual([first.id, second.id]);
  expect(list.counts).toMatchObject({ open: 1, resolved: 1 });
});

it("keeps the copies of two unreadable contents", async () => {
  for (const broken of ["{ first", "{ second"]) {
    localStorage.setItem(STORAGE_KEY, broken);
    await engine.listTickets();
  }
  expect(Object.values({ ...localStorage })).toEqual(expect.arrayContaining(["{ first", "{ second"]));
});

it("does not show a ticket without a real date", async () => {
  localStorage.setItem(STORAGE_KEY, JSON.stringify([{ ...(await add(INVOICE)), created_at: "yesterday-ish" }]));
  expect((await engine.listTickets()).items).toEqual([]);
});

it("does not save when the ticket is unknown", async () => {
  const setItem = vi.fn();
  const quiet = createLocalEngine(() => ({ getItem: () => "[]", removeItem: () => {}, setItem }));
  await expect(quiet.setStatus("TKT-NOPE", "open")).rejects.toThrow(/no ticket/);
  expect(setItem).not.toHaveBeenCalled();
});
