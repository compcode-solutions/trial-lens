import type { Filters } from "@/lib/types";

function humanPhase(p: string) {
  return p.replace(/^PHASE/, "Phase ").replace(/_/g, " ");
}

function humanStatus(s: string) {
  return s.replace(/_/g, " ").toLowerCase();
}

export function FilterChips({ filters }: { filters: Filters | undefined }) {
  if (!filters) return null;
  const chips: string[] = [];
  for (const p of filters.phases ?? []) chips.push(humanPhase(p));
  if (filters.status) chips.push(humanStatus(filters.status));
  if (filters.country) chips.push(filters.country);
  for (const id of filters.nct_ids ?? []) chips.push(id.toUpperCase());
  if (!chips.length) return null;

  return (
    <div className="chips" aria-label="Detected filters">
      {chips.map((c) => (
        <span key={c} className="chip">
          {c}
        </span>
      ))}
    </div>
  );
}