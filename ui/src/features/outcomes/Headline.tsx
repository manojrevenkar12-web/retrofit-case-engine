import { motion } from "framer-motion";
import { eur, hours, pct } from "../../lib/format";
import type { Design } from "../../lib/types";
import styles from "./Headline.module.css";

const MAIN = [
  { key: "status_quo", label: "Consultant visit + €/m² spreadsheet", color: "var(--consultant)" },
  { key: "llm_alone", label: "One multimodal model call", color: "var(--alone)" },
  { key: "engine", label: "This engine", color: "var(--engine)" },
];
const METRICS = [
  { key: "npv_error_median", label: "Gap between the promised and the real investment case (median)", fmt: eur },
  { key: "regret_mean", label: "Value lost against the best package, per building", fmt: eur },
  { key: "hours_median", label: "Time to a first priced recommendation (median)", fmt: hours },
] as const;

export function Headline({ designs }: { designs: Design[] }) {
  const by = Object.fromEntries(designs.map((d) => [d.design, d]));
  return (
    <div className={styles.grid}>
      {METRICS.map((m, mi) => {
        const max = Math.max(...MAIN.map((d) => by[d.key]![m.key]));
        return (
          <figure key={m.key} className={styles.metric}>
            <figcaption>{m.label}</figcaption>
            {MAIN.map((d, di) => {
              const v = by[d.key]![m.key];
              const w = m.key === "hours_median" ? Math.log10(v * 60 + 1) / Math.log10(max * 60 + 1) : v / max;
              return (
                <div key={d.key} className={styles.row} data-ours={d.key === "engine" || undefined}>
                  <span className={styles.name}>{d.label}</span>
                  <div className={styles.track} role="img" aria-label={`${d.label}: ${m.fmt(v)}`}>
                    <motion.span
                      className={styles.bar}
                      style={{ background: d.color, width: `${Math.max(w * 100, 1.5)}%` }}
                      initial={{ scaleX: 0 }}
                      animate={{ scaleX: 1 }}
                      transition={{ duration: 0.5, delay: 0.08 * (mi * 3 + di), ease: [0.2, 0, 0, 1] }}
                    />
                  </div>
                  <span className={styles.value}>{m.fmt(v)}</span>
                </div>
              );
            })}
          </figure>
        );
      })}
      <p className={styles.foot}>
        Fields read right: consultant {pct(by.status_quo!.field_accuracy)} (on site), one model call {pct(by.llm_alone!.field_accuracy)}, engine{" "}
        {pct(by.engine!.field_accuracy)}. Values invented for fields no document showed: {by.llm_alone!.hallucinated} vs {by.engine!.hallucinated}.
        Time on a log scale.
      </p>
    </div>
  );
}
