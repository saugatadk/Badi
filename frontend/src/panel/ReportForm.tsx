import { type FormEvent, useState } from "react";
import { messageOf } from "../api";
import { useOperator } from "../operator";
import { describeReport, ROAD_LABELS } from "../status";
import type { ReportResult, RoadStatus } from "../types";
import { useToast } from "../ui/Toasts";

const SOURCES = [
  { id: "src_scout", name: "Field scout", verifies: true },
  { id: "src_ndrrma", name: "NDRRMA bulletin", verifies: true },
  { id: "src_hotosm", name: "HOT mapping", verifies: false },
  { id: "src_operator", name: "Operator", verifies: false },
];
const REPORTABLE: RoadStatus[] = ["blocked", "verified_passable", "unknown"];

export function ReportForm({ roadId, onRecorded }: { roadId: string; onRecorded: () => void }) {
  const { signedIn, signIn, send } = useOperator();
  const notify = useToast();
  const [status, setStatus] = useState<RoadStatus>("blocked");
  const [source, setSource] = useState("src_scout");
  const [note, setNote] = useState("");
  const [override, setOverride] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const verifies = SOURCES.some(({ id, verifies }) => id === source && verifies);

  if (!signedIn) {
    return (
      <button type="button" onClick={signIn}>
        Sign in to file a report
      </button>
    );
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      const result = await send<ReportResult>("/api/observations", {
        road_id: roadId,
        reported_status: status,
        source_id: source,
        note,
        override: verifies && override,
      });
      notify(describeReport(result));
      setNote("");
      setOverride(false);
      onRecorded();
    } catch (failure) {
      setError(messageOf(failure));
    } finally {
      setBusy(false);
    }
  }

  return (
    <form className="report-form" onSubmit={submit}>
      <fieldset className="choices">
        <legend>The road is</legend>
        {REPORTABLE.map((value) => (
          <label key={value}>
            <input
              type="radio"
              name="report-status"
              checked={status === value}
              onChange={() => setStatus(value)}
            />
            {ROAD_LABELS[value]}
          </label>
        ))}
      </fieldset>
      <label className="field">
        According to
        <select value={source} onChange={(event) => setSource(event.target.value)}>
          {SOURCES.map(({ id, name }) => (
            <option key={id} value={id}>
              {name}
            </option>
          ))}
        </select>
      </label>
      <label className="field">
        What was seen
        <textarea
          rows={3}
          required
          maxLength={1000}
          placeholder="One lane cleared at km 4 by a local excavator"
          value={note}
          onChange={(event) => setNote(event.target.value)}
        />
      </label>
      {verifies ? (
        <label className="check">
          <input type="checkbox" checked={override} onChange={(event) => setOverride(event.target.checked)} />
          This settles any conflicting reports
        </label>
      ) : (
        status === "verified_passable" && (
          <p className="muted">
            This source can't verify a road. The report will be logged for a scout to check.
          </p>
        )
      )}
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      <button type="submit" className="primary" disabled={busy || !note.trim()}>
        {busy ? "Recording…" : "Record report"}
      </button>
    </form>
  );
}
