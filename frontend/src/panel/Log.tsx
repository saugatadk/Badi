import { formatTime } from "../status";
import type { Memory, Selection } from "../types";

interface LogProps {
  memories: Memory[] | undefined;
  error?: string;
  onSelect: (selection: Selection) => void;
}

export function Log({ memories, error, onSelect }: LogProps) {
  if (!memories) return <p className={error ? "error" : "muted"}>{error ?? "Loading the log…"}</p>;
  return (
    <>
      <h2>Event log</h2>
      <p className="muted">Every report, question and import, newest first.</p>
      {memories.length === 0 && <p>Nothing has been logged yet.</p>}
      <ol className="log">
        {memories.map(({ id, timestamp, agent_role, summary, road_id }) => (
          <li key={id}>
            <p className="log-meta">
              <time dateTime={timestamp}>{formatTime(timestamp)}</time> {agent_role}
            </p>
            <p>{summary}</p>
            {road_id && (
              <button type="button" className="link" onClick={() => onSelect({ kind: "road", id: road_id })}>
                Show road
              </button>
            )}
          </li>
        ))}
      </ol>
    </>
  );
}
