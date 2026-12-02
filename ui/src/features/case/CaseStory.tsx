import { AnimatePresence, motion } from "framer-motion";
import { useState } from "react";
import { DOC, FIELD, eur, keur, pkg } from "../../lib/format";
import type { Doc, Story } from "../../lib/types";
import { EnergyScale } from "../classes/EnergyScale";
import styles from "./CaseStory.module.css";

const ORDER = ["status_quo", "llm_alone", "engine"] as const;
const NAME = { status_quo: "Consultant", llm_alone: "One model call", engine: "This engine" } as const;
const COLOR = { status_quo: "var(--consultant)", llm_alone: "var(--alone)", engine: "var(--engine)" } as const;

function trap(doc: Doc, field: string): string | null {
  const s = doc.shows[field];
  if (!s) return null;
  if (s.unit.includes("AN")) return field === "living_area" ? "usable area AN, not living area" : "per m² AN";
  if (s.unit.includes("BGF")) return "gross floor area";
  if (s.unit.includes("m³")) return "cubic metres, not kWh";
  if (doc.kind === "energy_certificate" && doc.meta.outdated && field === "final_kwh_m2") return "issued before later renewals";
  return null;
}

function show(v: string | number | boolean | undefined, field = ""): string {
  if (v === undefined) return "–";
  if (typeof v === "boolean") return v ? "yes" : "no";
  if (typeof v === "number") return field === "year_built" ? String(Math.round(v)) : Math.round(v).toLocaleString("en-GB");
  return v;
}

function wrong(v: unknown, t: unknown): boolean {
  if (typeof t === "number" && typeof v === "number") return Math.abs(v - t) > 0.1 * Math.max(Math.abs(t), 1);
  return v !== t;
}

export function CaseStory({ stories }: { stories: Story[] }) {
  const [i, setI] = useState(0);
  const s = stories[i]!;
  const fields = ["living_area", "facade_done", "roof_done", "windows_done", "units", "heating"].filter(
    (f) => f === "living_area" || ORDER.some((d) => wrong(s.designs[d].believed[f], s.truth[f])),
  );
  const npvs = ORDER.flatMap((d) => [s.designs[d].predicted_npv, s.designs[d].true_npv]).concat(s.best_true.npv, 0);
  const lo = Math.min(...npvs);
  const hi = Math.max(...npvs);
  const x = (v: number) => ((v - lo) / (hi - lo || 1)) * 100;

  return (
    <div className={styles.wrap}>
      <div role="tablist" aria-label="Building" className={styles.tabs}>
        {stories.map((st, n) => (
          <button key={st.building.id} role="tab" type="button" aria-selected={n === i} className={styles.tab} onClick={() => setI(n)}>
            {st.building.units} flats, built {st.building.year_built}, {st.building.region}
          </button>
        ))}
      </div>
      <AnimatePresence mode="wait">
        <motion.div
          key={s.building.id}
          className={styles.grid}
          initial={{ opacity: 0, y: 8 }}
          animate={{ opacity: 1, y: 0 }}
          exit={{ opacity: 0, y: -6 }}
          transition={{ duration: 0.25, ease: [0.2, 0, 0, 1] }}
        >
          <section aria-labelledby="sent" className={styles.col}>
            <h3 id="sent">What the landlord sent</h3>
            {s.documents.map((d) => (
              <article key={d.id} className={styles.doc}>
                <h4>{DOC[d.kind] ?? d.kind}</h4>
                <dl>
                  {Object.entries(d.shows).map(([f, v]) => {
                    const t = trap(d, f);
                    return (
                      <div key={f} className={styles.line} data-trap={t ? "yes" : undefined}>
                        <dt>{v.where}</dt>
                        <dd>
                          {show(v.value, f)} <span className={styles.unit}>{v.unit === "visible" || v.unit === "carrier" || v.unit === "nameplate" ? "" : v.unit}</span>
                          {t ? <em className={styles.trap}>{t}</em> : null}
                        </dd>
                      </div>
                    );
                  })}
                </dl>
              </article>
            ))}
          </section>

          <section aria-labelledby="took" className={styles.col}>
            <h3 id="took">What each approach took from it</h3>
            <table className={styles.believed}>
              <thead>
                <tr>
                  <th scope="col">Field</th>
                  <th scope="col" className="num">True</th>
                  {ORDER.map((d) => (
                    <th key={d} scope="col" className="num">
                      {NAME[d]}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {fields.map((f) => (
                  <tr key={f}>
                    <th scope="row">{FIELD[f] ?? f}{f === "living_area" ? " (m²)" : ""}</th>
                    <td className="num">{show(s.truth[f], f)}</td>
                    {ORDER.map((d) => {
                      const v = s.designs[d].believed[f];
                      const bad = wrong(v, s.truth[f]);
                      return (
                        <td key={d} className={`num ${bad ? styles.bad : ""}`}>
                          {show(v, f)}
                          {bad ? <span className="sr-only"> (wrong)</span> : null}
                        </td>
                      );
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
            <p className={styles.note}>Values in red are wrong. The engine converts units in code and checks every field it reads twice.</p>
          </section>

          <section aria-labelledby="outcome" className={styles.col}>
            <h3 id="outcome">What it promised, and what the building delivers</h3>
            <p className={styles.best}>
              Best package for this building: <strong>{pkg(s.best_true.package)}</strong>, worth {eur(s.best_true.npv)} over 15 years.
            </p>
            <ul className={styles.dumbbells}>
              {ORDER.map((d) => {
                const r = s.designs[d];
                const a = x(r.true_npv);
                const b = x(r.predicted_npv);
                return (
                  <li key={d}>
                    <div className={styles.dname}>
                      <strong>{NAME[d]}</strong> <span>{pkg(r.package)}</span>
                    </div>
                    <div
                      className={styles.track}
                      role="img"
                      aria-label={`${NAME[d]}: promised ${eur(r.predicted_npv)}, delivers ${eur(r.true_npv)}`}
                    >
                      <span className={styles.zero} style={{ left: `${x(0)}%` }} />
                      <motion.span
                        className={styles.span}
                        style={{ background: COLOR[d], left: `${Math.min(a, b)}%` }}
                        initial={{ width: 0 }}
                        animate={{ width: `${Math.abs(b - a)}%` }}
                        transition={{ duration: 0.45, ease: [0.2, 0, 0, 1], delay: 0.15 }}
                      />
                      <span className={styles.real} style={{ left: `${a}%`, borderColor: COLOR[d], background: COLOR[d] }} />
                      <span className={styles.promise} style={{ left: `${b}%`, borderColor: COLOR[d] }} />
                    </div>
                    <div className={styles.values}>
                      promised {keur(r.predicted_npv)} · delivers {keur(r.true_npv)}
                    </div>
                  </li>
                );
              })}
            </ul>
            <p className={styles.key}>
              <span className={styles.keyPromise} /> promised <span className={styles.keyReal} /> delivered (net present value, 15 years)
            </p>
            <EnergyScale today={s.building.class} after={s.best_true.class_after} />
          </section>
        </motion.div>
      </AnimatePresence>
    </div>
  );
}
