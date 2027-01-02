import { afterEach, expect, it, vi } from "vitest";
import { ApiUnreachable, createHttpEngine, errorMessage } from "../lib/httpEngine.ts";

const engine = createHttpEngine("");
afterEach(() => vi.unstubAllGlobals());

function answerWith(body: string, status = 200) {
  const fetchMock = vi.fn<(url: string, init: RequestInit) => Promise<Response>>(async () => new Response(body, { status }));
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

it("sends the answers the way the API expects them", async () => {
  const fetchMock = answerWith("{}");
  await engine.nextStep({ issue_summary: "Charged twice" }, "hi");
  const [url, init] = fetchMock.mock.calls[0];
  expect(url).toBe("/api/intake/next");
  expect(init.method).toBe("POST");
  expect(JSON.parse(init.body as string)).toEqual({
    answers: [{ key: "issue_summary", answer: "Charged twice" }],
    language: "hi",
  });
});

it("escapes the ticket number", async () => {
  const fetchMock = answerWith("{}");
  await engine.setStatus("a/b", "resolved");
  expect(fetchMock.mock.calls[0][0]).toBe("/api/tickets/a%2Fb");
});

it("knows when the API is not running", async () => {
  vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("Failed to fetch")));
  await expect(engine.status()).rejects.toBeInstanceOf(ApiUnreachable);
  answerWith("", 502);
  await expect(engine.status()).rejects.toBeInstanceOf(ApiUnreachable);
  answerWith("", 500); // An older dev proxy. A crash of the API itself has a text.
  await expect(engine.status()).rejects.toBeInstanceOf(ApiUnreachable);
  answerWith("<!doctype html>");
  await expect(engine.status()).rejects.toBeInstanceOf(ApiUnreachable);
});

it("turns API errors into readable text", () => {
  expect(errorMessage(404, { detail: "There is no ticket with this number." })).toMatch(/no ticket/);
  expect(errorMessage(422, { detail: [{ loc: ["body", "draft", "title"], msg: "Too short" }] })).toBe("title: Too short");
  expect(errorMessage(500, null)).toMatch(/500/);
});

it("reports a crash of the API as an error, not as a missing API", async () => {
  answerWith("Internal Server Error", 500);
  const failure = await engine.status().catch((problem: unknown) => problem);
  expect(failure).toBeInstanceOf(Error);
  expect(failure).not.toBeInstanceOf(ApiUnreachable);
  expect((failure as Error).message).toMatch(/500/);
});

it("accepts an API address with a slash at the end", async () => {
  const fetchMock = answerWith("{}");
  await createHttpEngine("http://127.0.0.1:8000/").status();
  expect(fetchMock.mock.calls[0][0]).toBe("http://127.0.0.1:8000/api/status");
});
