import type { Citation } from "@/lib/types";

export function CitationList({ citations }: { citations: Citation[] }) {
  if (!citations.length) return null;
  return (
    <div>
      <strong style={{ fontSize: "0.9rem" }}>Records cited</strong>
      <ul className="cite-list">
        {citations.map((c) => (
          <li key={c.nct_id}>
            <a href={c.url} target="_blank" rel="noopener noreferrer">
              {c.nct_id}
            </a>
            {" — "}
            {c.title}
          </li>
        ))}
      </ul>
    </div>
  );
}