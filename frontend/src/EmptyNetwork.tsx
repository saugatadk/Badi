import { type DragEvent, useState } from "react";
import { messageOf } from "./api";
import { useOperator } from "./operator";
import type { ImportResult } from "./types";
import { useToast } from "./ui/Toasts";

/** Shown when the graph holds nothing. Loads a network from a file, or the bundled sample. */
export function EmptyNetwork({ onImported }: { onImported: () => void }) {
  const { signedIn, signIn, send } = useOperator();
  const notify = useToast();
  const [busy, setBusy] = useState(false);
  const [dragging, setDragging] = useState(false);
  const [error, setError] = useState("");

  async function load(path: string, file?: File) {
    if (!signedIn) return signIn();
    setBusy(true);
    setError("");
    try {
      const result = await send<ImportResult>(path, file ? await file.text() : undefined);
      notify(result.message);
      onImported();
    } catch (failure) {
      setError(messageOf(failure));
    } finally {
      setBusy(false);
    }
  }

  const importFile = (file: File | undefined) => file && load("/api/graph/import-json", file);

  function drop(event: DragEvent) {
    event.preventDefault();
    setDragging(false);
    void importFile(event.dataTransfer.files[0]);
  }

  return (
    <main className="empty surface">
      <h2>No network loaded</h2>
      <p>
        Badi needs places and the roads between them. Import a JSON file, or start with the Trishuli sample.
      </p>
      <label
        className="drop"
        data-dragging={dragging}
        onDragOver={(event) => {
          event.preventDefault();
          setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={drop}
      >
        <strong>Drop a network file here</strong>
        <span>or choose one from this computer</span>
        <input
          type="file"
          accept=".json,.geojson,application/json"
          className="visually-hidden"
          disabled={busy}
          onClick={(event) => {
            if (signedIn) return;
            event.preventDefault();
            signIn();
          }}
          onChange={(event) => {
            void importFile(event.target.files?.[0]);
            event.target.value = "";
          }}
        />
      </label>
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      <div className="empty-actions">
        <button
          type="button"
          className="primary"
          disabled={busy}
          onClick={() => load("/api/graph/import-json?sample=true")}
        >
          {busy ? "Importing…" : "Load the sample"}
        </button>
        <a href="/api/graph/sample-download" download>
          Download it as a template
        </a>
      </div>
    </main>
  );
}
