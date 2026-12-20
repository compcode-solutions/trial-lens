import { AskWorkspace } from "@/components/AskWorkspace";
import { loadEvals } from "@/lib/evals";

export const dynamic = "force-static";

export default function HomePage() {
  const { records, data_date } = loadEvals();
  const day = new Date(`${data_date}T00:00:00Z`).toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric", timeZone: "UTC" });
  return <AskWorkspace records={records.toLocaleString("en-IN")} day={day} />;
}
