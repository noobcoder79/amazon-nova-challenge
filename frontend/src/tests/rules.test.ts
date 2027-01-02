import { describe, expect, it } from "vitest";
import cases from "../../../shared/cases.json";
import golden from "../../../shared/golden.json";
import samples from "../../../shared/samples.json";
import { buildBrief } from "../lib/intake.ts";
import { analyzeWithRules } from "../lib/rules.ts";
import { chars, shorten } from "../lib/text.ts";
import type { Answers } from "../types.ts";

const saved = golden as Record<string, { transcript: string; result: unknown }>;

describe("the browser rules give the same result as the Python rules", () => {
  it.each(cases)("$name", (item) => {
    const sample = samples.find((s) => s.id === item.sample);
    const transcript = sample ? buildBrief(sample.answers as Answers) : item.transcript!;
    expect(transcript).toBe(saved[item.name].transcript);

    const result = analyzeWithRules(transcript);
    expect(result.draft).toMatchObject(item.expect);
    expect(result).toEqual(saved[item.name].result);
  });

  it("covers the whole golden file", () => {
    expect(Object.keys(saved)).toEqual(cases.map((item) => item.name));
  });
});

describe("shorten", () => {
  it("counts an emoji as one character, like Python", () => {
    expect(shorten("🚀🚀🚀", 3)).toBe("🚀🚀🚀");
    expect(shorten("🚀🚀🚀🚀", 3)).toBe("🚀🚀…");
    expect(chars(shorten("one two three four", 12)).length).toBeLessThanOrEqual(12);
  });
});
