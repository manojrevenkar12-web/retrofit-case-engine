import { eur } from "../../lib/format";
import type { Snapshot } from "../../lib/types";

const ROWS = [
  { key: "no_check", label: "No check" },
  { key: "llm_alone", label: "A model reads the quote alone" },
  { key: "engine", label: "Engine: quantities from the documents, prices from past projects" },
] as const;

export function Quotes({ quotes }: { quotes: Snapshot["quotes"] }) {
  return (
    <div className="scroll">
      <table>
        <caption className="sr-only">Contractor quote checks, held-out runs</caption>
        <thead>
          <tr>
            <th scope="col">Check</th>
            <th scope="col" className="num">Problems caught</th>
            <th scope="col" className="num">Lines flagged wrongly</th>
            <th scope="col" className="num">Overbilling stopped</th>
          </tr>
        </thead>
        <tbody>
          {ROWS.map((r) => {
            const q = quotes[r.key];
            return (
              <tr key={r.key} className={r.key === "engine" ? "ours" : undefined}>
                <th scope="row">{r.label}</th>
                <td className="num">
                  {q.caught} of {q.with_problem}
                </td>
                <td className="num">
                  {q.false_flags} of {q.lines}
                </td>
                <td className="num">
                  {eur(q.prevented)} of {eur(q.overbilled)}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
