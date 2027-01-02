import { expect, it } from "vitest";
import { finishDraft } from "../lib/draft.ts";
import { analyzeWithRules } from "../lib/rules.ts";

const { draft } = analyzeWithRules("The invoice is wrong.");

it("splits and trims the next actions", () => {
  const result = finishDraft(draft, " Call back \n\nSend the invoice\n");
  expect(result.problems).toEqual([]);
  expect(result.draft.next_actions).toEqual(["Call back", "Send the invoice"]);
});

it("names every problem before anything is sent", () => {
  const { problems } = finishDraft({ ...draft, title: "  x ", customer_impact: "a".repeat(501) }, "1\n2\n3\n4\n5\n6\n7");
  expect(problems).toEqual([
    "Title needs at least 5 characters.",
    "Customer impact is too long: 501 of 500 characters.",
    "Next actions can have at most 6 lines.",
  ]);
});

it("limits the length of one action, like the API", () => {
  expect(finishDraft(draft, "x".repeat(300)).problems).toEqual([]);
  expect(finishDraft(draft, "x".repeat(301)).problems).toEqual(["Each next action can have at most 300 characters."]);
});
