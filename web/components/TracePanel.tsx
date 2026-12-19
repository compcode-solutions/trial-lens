import type { AgentStep } from "@/lib/types";

export function TracePanel({ trace }: { trace: AgentStep[] | undefined }) {
  if (!trace?.length) return null;
  return (
    <div className="card trace">
      <strong>Agent trace</strong>
      <table>
        <thead>
          <tr>
            <th>#</th>
            <th>Tool</th>
            <th>Args</th>
            <th>Results</th>
            <th>ms</th>
            <th>tokens</th>
          </tr>
        </thead>
        <tbody>
          {trace.map((s) => (
            <tr key={s.n}>
              <td>{s.n}</td>
              <td>{s.tool}</td>
              <td>
                <code>{JSON.stringify(s.args)}</code>
                {s.error ? (
                  <div className="error">{s.error}</div>
                ) : null}
              </td>
              <td>{s.results}</td>
              <td>{s.ms}</td>
              <td>{s.tokens}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}