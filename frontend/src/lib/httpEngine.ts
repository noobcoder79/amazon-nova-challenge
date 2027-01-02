import type { Engine } from "../types.ts";

export class ApiUnreachable extends Error {
  constructor() {
    super("The API does not answer.");
  }
}

interface ValidationItem {
  loc?: (string | number)[];
  msg?: string;
}

/** FastAPI sends a text for its own errors and a list for invalid input. */
export function errorMessage(status: number, body: unknown): string {
  const detail = (body as { detail?: unknown } | null)?.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail) && detail.length) {
    return (detail as ValidationItem[]).map((item) => `${item.loc?.at(-1) ?? "input"}: ${item.msg}`).join(". ");
  }
  return `The API answered with an error (${status}).`;
}

export function createHttpEngine(baseUrl: string): Engine {
  const root = baseUrl.replace(/\/+$/, "");

  async function call<T>(path: string, method = "GET", body?: unknown): Promise<T> {
    let response: Response;
    try {
      response = await fetch(`${root}/api${path}`, {
        method,
        ...(body === undefined
          ? {}
          : { headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }),
      });
    } catch {
      throw new ApiUnreachable();
    }
    const text = await response.text().catch(() => "");
    let data: unknown = null;
    try {
      data = JSON.parse(text);
    } catch {
      // Not JSON. The status decides below what that means.
    }
    if (!response.ok) {
      // A proxy answers like this when the API is not running. A 500 with a text comes from the API itself.
      const fromProxy = [502, 503, 504].includes(response.status) || (response.status === 500 && !text);
      if (fromProxy && data === null) throw new ApiUnreachable();
      throw new Error(errorMessage(response.status, data));
    }
    if (data === null) throw new ApiUnreachable();
    return data as T;
  }

  return {
    kind: "http",
    status: () => call("/status"),
    nextStep: (answers, language) =>
      call("/intake/next", "POST", {
        answers: Object.entries(answers).map(([key, answer]) => ({ key, answer })),
        language,
      }),
    analyze: (transcript, language) => call("/analyze", "POST", { transcript, language }),
    createTicket: (transcript, draft) => call("/tickets", "POST", { transcript, draft }),
    listTickets: () => call("/tickets?limit=100"),
    setStatus: (id, status) => call(`/tickets/${encodeURIComponent(id)}`, "PATCH", { status }),
  };
}
