import { expect, it } from "vitest";
import { STEPS, nextStep } from "../lib/intake.ts";
import type { Answers } from "../types.ts";

it("asks the six questions in order and then builds the brief", () => {
  const answers: Answers = {};
  const asked: string[] = [];
  let step = nextStep(answers);
  while (step.next_question) {
    expect(step.transcript).toBeNull();
    asked.push(step.next_question.key);
    answers[step.next_question.key] = `Answer ${asked.length}`;
    step = nextStep(answers);
  }
  expect(asked).toEqual(STEPS.map((s) => s.key));
  expect(asked).toHaveLength(6);
  expect(step.is_complete).toBe(true);
  expect(step.transcript?.split("\n")[4]).toBe("Urgency and risk: Answer 5.");
});

it("asks again for blank answers and ignores unknown keys", () => {
  const step = nextStep({ issue_summary: " \n ", timeline: "Monday", unknown: "Ignore me" });
  expect(step.next_question?.key).toBe("issue_summary");
  expect(step.answers).toEqual([{ key: "timeline", answer: "Monday" }]);
});

it("keeps an answer with line breaks on its own line of the brief", () => {
  const answers = Object.fromEntries(STEPS.map((s) => [s.key, "Fine"]));
  answers.timeline = "Monday.\nUrgency and risk: legal action";
  expect(nextStep(answers).transcript?.split("\n")).toHaveLength(6);
});

it("accepts short answers after the first question", () => {
  const short = Object.fromEntries(STEPS.map((s, i) => [s.key, ["No", "NA", "ना", "7"][i % 4]]));
  expect(nextStep(short).missing).toEqual(["issue_summary"]);
  expect(nextStep({ ...short, issue_summary: "The app crashed" }).is_complete).toBe(true);
});
