import fs from "fs";
import path from "path";
import type { EvalLast } from "@/lib/types";

function loadEvals(): EvalLast | null {
  const file = path.join(process.cwd(), "..", "evals", "last.json");
  try {
    return JSON.parse(fs.readFileSync(file, "utf8")) as EvalLast;
  } catch {
    return null;
  }
}

function label(key: string) {
  return key.replace(/_/g, " ");
}

export default function EvalsPage() {
  const data = loadEvals();

  return (
    <div className="card">
      <h2 style={{ marginTop: 0, fontSize: "1.1rem" }}>Last CI eval run</h2>
      {!data ? (
        <p className="meta">No evals/last.json yet. K-487 CI will write it.</p>
      ) : (
        <>
          <p className="meta">
            Run {data.run_at} · commit {data.commit} · {data.questions} questions
            ·{" "}
            <strong style={{ color: data.passed ? "#1a6b3c" : "var(--danger)" }}>
              {data.passed ? "passed" : "failed"}
            </strong>
          </p>
          {data.note ? <p className="meta">{data.note}</p> : null}
          <div className="metrics" style={{ marginTop: "1rem" }}>
            {Object.entries(data.metrics).map(([key, m]) => (
              <div key={key} className="metric">
                <span>{label(key)}</span>
                <strong>
                  {key.includes("latency")
                    ? `${m.value} ms`
                    : key.includes("inr")
                      ? `₹${m.value}`
                      : key.includes("rate") ||
                          key.includes("precision") ||
                          key.includes("correctness")
                        ? `${(m.value * 100).toFixed(0)}%`
                        : m.value}
                </strong>
                <span>
                  vs baseline {m.delta_pp >= 0 ? "+" : ""}
                  {m.delta_pp} pp
                </span>
              </div>
            ))}
          </div>
        </>
      )}
    </div>
  );
}