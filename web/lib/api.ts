import type { AgentResponse, AskResponse } from "./types";

async function post<T>(path: string, question: string): Promise<T> {
  const res = await fetch(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ question }),
  });
  const body = await res.json().catch(() => ({}));
  if (!res.ok) {
    const msg =
      typeof body.detail === "string"
        ? body.detail
        : `Request failed (${res.status})`;
    throw new Error(msg);
  }
  return body as T;
}

export function askQuestion(question: string) {
  return post<AskResponse>("/api/ask", question);
}

export function agentQuestion(question: string) {
  return post<AgentResponse>("/api/agent", question);
}