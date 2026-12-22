import { useState } from "react";
import type { Mission, Selection } from "../types";

const CRITICAL_SCORE = 80;

const FILTERS: Record<string, (mission: Mission) => boolean> = {
  All: () => true,
  "Only route left": (mission) => mission.sole_lifeline_count > 0,
  Critical: (mission) => mission.priority_score >= CRITICAL_SCORE,
};

interface MissionsProps {
  missions: Mission[] | undefined;
  error?: string;
  onSelect: (selection: Selection) => void;
}

export function Missions({ missions, error, onSelect }: MissionsProps) {
  const [filter, setFilter] = useState("All");
  if (!missions) return <p className={error ? "error" : "muted"}>{error ?? "Loading missions…"}</p>;
  const shown = missions.filter(FILTERS[filter] ?? (() => true));

  return (
    <>
      <h2>Roads to scout first</h2>
      <p className="muted">Ranked by how many households depend on a road nobody has confirmed.</p>
      <fieldset className="choices">
        <legend className="visually-hidden">Filter missions</legend>
        {Object.entries(FILTERS).map(([name, matches]) => (
          <label key={name}>
            <input
              type="radio"
              name="mission-filter"
              checked={filter === name}
              onChange={() => setFilter(name)}
            />
            {name} <span>{missions.filter(matches).length}</span>
          </label>
        ))}
      </fieldset>
      {shown.length === 0 && <p className="muted">No missions match.</p>}
      <ol className="missions">
        {shown.map((mission) => (
          <li key={mission.id}>
            <button type="button" onClick={() => onSelect({ kind: "road", id: mission.road_id })}>
              <span className="mission-name">{mission.road_name}</span>
              <span className="mission-score">
                <span className="visually-hidden">Priority </span>
                {Math.round(mission.priority_score)}
              </span>
              <meter min={0} max={100} value={mission.priority_score} aria-hidden="true" />
              <span className="mission-reason">{mission.reason}</span>
            </button>
          </li>
        ))}
      </ol>
    </>
  );
}
