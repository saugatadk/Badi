import { useState } from "react";
import { messageOf } from "./api";
import { useOperator } from "./operator";
import { describeReport } from "./status";
import type { ImportResult, Network, ReportResult, Selection } from "./types";
import { ConfirmDialog } from "./ui/Dialog";
import { useToast } from "./ui/Toasts";

interface HeaderProps {
  network: Network | undefined;
  missionCount: number | undefined;
  onSelect: (selection: Selection) => void;
  onChanged: () => void;
  /** Called after the whole network was replaced or erased. */
  onReplaced: () => void;
}

export function Header({ network, missionCount, ...actions }: HeaderProps) {
  const { signedIn, signIn, signOut } = useOperator();
  return (
    <header className="bar surface">
      <h1>
        <span lang="ne">बाढी</span> Badi
      </h1>
      <p className="region">Trishuli corridor</p>
      {network && !network.is_empty && (
        <dl className="facts">
          <Fact value={network.bridge_summary["Washed out"]} label="bridges washed out" />
          <Fact value={network.building_summary?.by_status?.Destroyed} label="buildings destroyed" />
          <Fact value={missionCount} label="roads to scout" />
        </dl>
      )}
      <div className="bar-actions">
        {signedIn && network && !network.is_empty && <NetworkMenu {...actions} />}
        <button type="button" onClick={signedIn ? signOut : signIn}>
          {signedIn ? "Sign out" : "Operator sign-in"}
        </button>
      </div>
    </header>
  );
}

function Fact({ value, label }: { value: number | undefined; label: string }) {
  if (value === undefined) return null;
  return (
    <div>
      <dt>{label}</dt>
      <dd>{value.toLocaleString()}</dd>
    </div>
  );
}

function NetworkMenu({ onSelect, onChanged, onReplaced }: Omit<HeaderProps, "network" | "missionCount">) {
  const { send } = useOperator();
  const notify = useToast();
  const [confirming, setConfirming] = useState<"reset" | "wipe" | null>(null);

  async function simulateLandslide() {
    try {
      const result = await send<ReportResult>("/api/demo/trigger-landslide");
      notify(`Simulated landslide. ${describeReport(result)}`);
      onSelect({ kind: "road", id: result.road_id });
      onChanged();
    } catch (error) {
      notify(messageOf(error), "error");
    }
  }

  return (
    <>
      <button type="button" popoverTarget="network-menu">
        Network
      </button>
      <div id="network-menu" className="menu surface" popover="auto">
        <button
          type="button"
          popoverTarget="network-menu"
          popoverTargetAction="hide"
          onClick={simulateLandslide}
        >
          Simulate a landslide
          <small>Blocks Syabrubesi–Dhunche</small>
        </button>
        <button
          type="button"
          popoverTarget="network-menu"
          popoverTargetAction="hide"
          onClick={() => setConfirming("reset")}
        >
          Reload sample network…
          <small>Discards reports and log</small>
        </button>
        <button
          type="button"
          popoverTarget="network-menu"
          popoverTargetAction="hide"
          onClick={() => setConfirming("wipe")}
        >
          Erase network…
          <small>Then import your own file</small>
        </button>
      </div>
      {confirming === "reset" && (
        <ConfirmDialog
          title="Reload the sample network?"
          action="Reload sample"
          onClose={() => setConfirming(null)}
          onConfirm={async () => {
            notify((await send<ImportResult>("/api/demo/reset")).message);
            onReplaced();
          }}
        >
          <p>
            All field reports, missions and logged events will be replaced by the bundled Trishuli dataset.
          </p>
        </ConfirmDialog>
      )}
      {confirming === "wipe" && (
        <ConfirmDialog
          title="Erase the whole network?"
          action="Erase network"
          onClose={() => setConfirming(null)}
          onConfirm={async () => {
            await send("/api/graph/wipe");
            notify("Network erased.");
            onReplaced();
          }}
        >
          <p>Every place, road, bridge, report and logged event will be deleted. This can't be undone.</p>
        </ConfirmDialog>
      )}
    </>
  );
}
