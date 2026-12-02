import { DESIGN, eur, hours, pct } from "../../lib/format";
import type { Design } from "../../lib/types";

export function Ablations({ designs }: { designs: Design[] }) {
  return (
    <div className="scroll">
      <table>
        <caption className="sr-only">Every design and the engine without each part, held-out runs</caption>
        <thead>
          <tr>
            <th scope="col">Design</th>
            <th scope="col" className="num">Fields right</th>
            <th scope="col" className="num">Values invented</th>
            <th scope="col" className="num">Value lost per building</th>
            <th scope="col" className="num">Wrong calls</th>
            <th scope="col" className="num">Capex error</th>
            <th scope="col" className="num">Promise gap</th>
            <th scope="col" className="num">Reviews</th>
            <th scope="col" className="num">Time (median)</th>
            <th scope="col" className="num">Model € / case</th>
          </tr>
        </thead>
        <tbody>
          {designs.map((d) => (
            <tr key={d.design} className={d.design === "engine" ? "ours" : undefined}>
              <th scope="row">{DESIGN[d.design] ?? d.design}</th>
              <td className="num">{pct(d.field_accuracy)}</td>
              <td className="num">{d.hallucinated}</td>
              <td className="num">{eur(d.regret_mean)}</td>
              <td className="num">{pct(d.wrong_share)}</td>
              <td className="num">{pct(d.capex_ape_median)}</td>
              <td className="num">{eur(d.npv_error_median)}</td>
              <td className="num">{d.reviews}</td>
              <td className="num">{hours(d.hours_median)}</td>
              <td className="num">{d.model_eur_per_case ? `€${d.model_eur_per_case.toFixed(3)}` : "–"}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
