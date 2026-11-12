import type { RequiredDoc } from "../api/types";

/** One attach row per required document type. "Attach" adds a prepared synthetic document: the system reads its
 * pre-extracted fields, never a file's contents. A row left unattached is how a missing-document case is made. */
export function DocumentUploads({ documents, attached, onToggle }: {
  documents: RequiredDoc[]; attached: string[]; onToggle: (type: string) => void;
}) {
  return (
    <fieldset>
      <legend>Documents</legend>
      <p>These documents are required. Attach each one you have; you can add the rest later.</p>
      {documents.map((d) => {
        const on = attached.includes(d.document_type);
        return (
          <div className="attach-row" key={d.document_type}>
            <span className="name">{d.label} <em>(required)</em></span>
            <span aria-live="polite">{on ? `Attached: ${d.sample_file_name}` : "Not attached"}</span>
            <button type="button" aria-pressed={on} aria-label={`${on ? "Remove" : "Attach sample document for"} ${d.label}`}
              onClick={() => onToggle(d.document_type)}>{on ? "Remove" : "Attach sample document"}</button>
          </div>
        );
      })}
    </fieldset>
  );
}
