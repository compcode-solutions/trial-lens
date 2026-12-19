"use client";

import { useState } from "react";
import { agentQuestion, askQuestion } from "@/lib/api";
import type { AgentResponse, AskResponse } from "@/lib/types";
import { CitationList } from "./CitationList";
import { FilterChips } from "./FilterChips";
import { TracePanel } from "./TracePanel";

type Mode = "ask" | "agent";

const samples = [
  "Which phase 3 trials for type 2 diabetes are recruiting in India?",
  "Should I join a diabetes trial?",
];

export function AskWorkspace() {
  const [mode, setMode] = useState<Mode>("ask");
  const [question, setQuestion] = useState(samples[0]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [askResult, setAskResult] = useState<AskResponse | null>(null);
  const [agentResult, setAgentResult] = useState<AgentResponse | null>(null);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setLoading(true);
    setError(null);
    setAskResult(null);
    setAgentResult(null);
    try {
      if (mode === "ask") {
        setAskResult(await askQuestion(question.trim()));
      } else {
        setAgentResult(await agentQuestion(question.trim()));
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Something went wrong.");
    } finally {
      setLoading(false);
    }
  }

  const result = mode === "ask" ? askResult : agentResult;

  return (
    <>
      <div className="card">
        <p className="meta" style={{ marginTop: 0 }}>
          Ask questions about public clinical trial records. Answers cite NCT
          ids only; this is not medical advice.
        </p>
        <div className="row">
          <button
            type="button"
            className={`ghost ${mode === "ask" ? "active" : ""}`}
            onClick={() => setMode("ask")}
          >
            Direct search
          </button>
          <button
            type="button"
            className={`ghost ${mode === "agent" ? "active" : ""}`}
            onClick={() => setMode("agent")}
          >
            Agent (tools)
          </button>
        </div>
        <form onSubmit={submit}>
          <label htmlFor="q">Your question</label>
          <textarea
            id="q"
            value={question}
            onChange={(ev) => setQuestion(ev.target.value)}
            maxLength={500}
            required
          />
          <div className="row">
            <button type="submit" disabled={loading}>
              {loading ? "Working…" : "Ask"}
            </button>
            {samples.map((s) => (
              <button
                key={s}
                type="button"
                className="ghost"
                onClick={() => setQuestion(s)}
              >
                Example
              </button>
            ))}
          </div>
        </form>
      </div>

      {error ? (
        <div className="card error" role="alert">
          {error}
        </div>
      ) : null}

      {result ? (
        <>
          <div className="card">
            <FilterChips filters={result.filters} />
            <div className="answer" aria-live="polite">
              {result.text}
            </div>
            <div className="meta">
              {result.refused
                ? "Refused (safety)."
                : result.covered
                  ? "Answer supported by cited records."
                  : "Not covered by loaded records."}
              {typeof result.dropped === "number" && result.dropped > 0
                ? ` ${result.dropped} sentence(s) dropped for missing citations.`
                : ""}
              {mode === "agent" && agentResult?.stopped
                ? ` Stopped: ${agentResult.stopped}.`
                : ""}
            </div>
            <CitationList citations={result.citations} />
          </div>
          {mode === "agent" ? (
            <TracePanel trace={agentResult?.trace} />
          ) : null}
        </>
      ) : null}
    </>
  );
}