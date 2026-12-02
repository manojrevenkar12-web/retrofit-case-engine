import type { Snapshot } from "../../lib/types";

const NAMES: Record<string, string> = {
  model_memory: "Model memory",
  rule_book: "Rule book with citations",
  rule_book_no_threshold: "Rule book, always answering",
};
const SPLIT: Record<string, string> = { questions: "tuning questions", heldout_questions: "held-out questions" };

export function Rules({ rag }: { rag: Snapshot["rag"] }) {
  const splits = Object.keys(rag);
  if (!splits.length) return null;
  return (
    <div className="scroll">
      <table>
        <caption className="sr-only">Rule questions answered from model memory or the rule book</caption>
        <thead>
          <tr>
            <th scope="col">Answered from</th>
            <th scope="col">Set</th>
            <th scope="col" className="num">Right</th>
            <th scope="col" className="num">Wrong</th>
            <th scope="col" className="num">Said it cannot answer (rightly / wrongly)</th>
          </tr>
        </thead>
        <tbody>
          {splits.flatMap((sp) =>
            Object.entries(rag[sp]!).map(([k, v]) => (
              <tr key={`${sp}-${k}`} className={k === "rule_book" ? "ours" : undefined}>
                <th scope="row">{NAMES[k] ?? k}</th>
                <td>{SPLIT[sp] ?? sp}</td>
                <td className="num">{v.right}</td>
                <td className="num">{v.wrong}</td>
                <td className="num">
                  {v.refused_right} / {v.refused_wrong}
                </td>
              </tr>
            )),
          )}
        </tbody>
      </table>
    </div>
  );
}
