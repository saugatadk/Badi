import type { KeyboardEvent, ReactNode } from "react";

export type Tab = "ask" | "missions" | "details" | "log";

const TABS: { id: Tab; label: string }[] = [
  { id: "ask", label: "Ask" },
  { id: "missions", label: "Missions" },
  { id: "details", label: "Details" },
  { id: "log", label: "Log" },
];

interface PanelProps {
  tab: Tab;
  onTab: (tab: Tab) => void;
  open: boolean;
  onToggle: () => void;
  missionCount: number | undefined;
  children: Record<Tab, ReactNode>;
}

export function Panel({ tab, onTab, open, onToggle, missionCount, children }: PanelProps) {
  function moveFocus(event: KeyboardEvent) {
    const step = { ArrowRight: 1, ArrowLeft: -1 }[event.key];
    if (!step) return;
    const index = TABS.findIndex(({ id }) => id === tab);
    const next = TABS[(index + step + TABS.length) % TABS.length];
    if (!next) return;
    onTab(next.id);
    document.getElementById(`tab-${next.id}`)?.focus();
  }

  return (
    <>
      <aside className="panel surface" data-open={open} inert={!open}>
        <div className="panel-bar">
          <div role="tablist" aria-label="Panel" onKeyDown={moveFocus}>
            {TABS.map(({ id, label }) => (
              <button
                key={id}
                id={`tab-${id}`}
                type="button"
                role="tab"
                aria-selected={tab === id}
                aria-controls={`pane-${id}`}
                tabIndex={tab === id ? 0 : -1}
                onClick={() => onTab(id)}
              >
                {label}
                {id === "missions" && missionCount !== undefined && (
                  <span className="count"> {missionCount}</span>
                )}
              </button>
            ))}
          </div>
          <button type="button" onClick={onToggle} title="Hide panel (Alt+D)">
            Hide
          </button>
        </div>
        {TABS.map(({ id }) => (
          // Hidden panes stay mounted, so a conversation or a half-written report survives a tab change.
          <div
            key={id}
            id={`pane-${id}`}
            className={`pane pane-${id}`}
            role="tabpanel"
            aria-labelledby={`tab-${id}`}
            hidden={tab !== id}
          >
            {children[id]}
          </div>
        ))}
      </aside>
      {!open && (
        <button type="button" className="panel-opener surface" onClick={onToggle} title="Show panel (Alt+D)">
          Show panel
        </button>
      )}
    </>
  );
}
