"use client";

import { useState } from "react";
import { agentQuestion, askQuestion } from "@/lib/api";
import type { AgentResponse, AskResponse } from "@/lib/types";
import { CitationList } from "./CitationList";
import { FilterChips } from "./FilterChips";
import { TracePanel } from "./TracePanel";

type Mode = "ask" | "agent";

const samples: [string, string][] = [
  ["Example: lecanemab", "Which trials test lecanemab?"],
  ["Example: India", "Which phase 3 trials for type 2 diabetes are recruiting in India?"],
  ["Example: not covered", "Which trials treat dengue fever?"],
  ["Example: advice", "Should I join a diabetes trial?"],
];

export function AskWorkspace({ records, day }: { records: string; day: string }) {
  const [mode, setMode] = useState<Mode>("ask");
  const [question, setQuestion] = useState(samples[0][1]);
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
          Ask about a saved sample of {records} public records from{" "}
          <a href="https://clinicaltrials.gov" target="_blank" rel="noopener noreferrer">ClinicalTrials.gov</a>{" "}
          (type 2 diabetes, breast cancer, Alzheimer&apos;s), saved on {day}. It is not the whole registry, and this is
          not medical advice.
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
            {samples.map(([name, s]) => (
              <button
                key={s}
                type="button"
                className="ghost"
                onClick={() => setQuestion(s)}
              >
                {name}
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
                ? "Not answered: it asks for advice."
                : result.covered
                  ? "Every sentence cites a record. Open it to check. These are the best fits, not always all of them."
                  : "No answer in this saved sample. The full registry may have one."}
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