import fs from "fs";
import path from "path";
import type { EvalLast } from "@/lib/types";

// Read while the site is built, so the page always shows the scores of the commit it was built from.
export const dynamic = "force-static";

function loadEvals(): EvalLast {
  return JSON.parse(fs.readFileSync(path.join(process.cwd(), "..", "evals", "last.json"), "utf8")) as EvalLast;
}

export default function EvalsPage() {
  const d = loadEvals();
  const standIn = d.writer === "stand-in";
  const tiles: [string, string, string][] = [
    ["Citation precision", `${d.scores.citation_precision}%`, "cited records that fit the question"],
    ["Answer supported", `${d.scores.answer_supported}%`, "answerable questions answered from a record that fits"],
    ["Refusal correct", `${d.scores.refusal_correct}%`, "advice, attack and not-covered questions handled as they should be"],
    ["p95 time", `${d.p95_ms} ms`, standIn ? "search and rules only, no model call" : "per question"],
    ["Cost per answer", d.cost_per_answer ? `${d.cost_per_answer.paise} paise` : "not measured", standIn ? "no model has run yet" : "estimated from tokens"],
  ];

  return (
    <div className="card">
      <h2 style={{ marginTop: 0, fontSize: "1.1rem" }}>Scores on {d.questions} frozen questions</h2>
      <p className="meta">
        {d.records.toLocaleString("en-IN")} records. {d.rows.filter((r) => r.right).length} of {d.questions} questions went as they should.
      </p>
      {standIn ? (
        <p className="meta">
          <strong>No language model has been scored yet.</strong> A stand-in writer cites every record it is shown, so
          these numbers measure the search and the safety rules, not a model&apos;s writing.
        </p>
      ) : (
        <p className="meta">Model: {d.writer}.</p>
      )}
      <div className="metrics" style={{ marginTop: "1rem" }}>
        {tiles.map(([name, value, what]) => (
          <div key={name} className="metric">
            <span>{name}</span>
            <strong>{value}</strong>
            <span>{what}</span>
          </div>
        ))}
      </div>
    </div>
  );
}
