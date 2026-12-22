import { useToast } from "./Toasts";

/** The exact graph queries behind a result, collapsed by default. */
export function Queries({ cypher }: { cypher: string }) {
  const notify = useToast();

  async function copy() {
    try {
      await navigator.clipboard.writeText(cypher);
      notify("Queries copied.");
    } catch {
      notify("The browser blocked copying. Select the text instead.", "error");
    }
  }

  return (
    <details className="queries">
      <summary>Graph queries behind this</summary>
      <pre>
        <code>{cypher}</code>
      </pre>
      <button type="button" onClick={copy}>
        Copy
      </button>
    </details>
  );
}
