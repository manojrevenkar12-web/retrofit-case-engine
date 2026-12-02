import { motion } from "framer-motion";
import { CLASS_VAR } from "../../lib/format";
import type { Snapshot } from "../../lib/types";
import styles from "./ClassShift.module.css";

export function ClassShift({ classes }: { classes: Snapshot["classes"] }) {
  const max = Math.max(...classes.before, ...classes.after);
  const label = classes.names.map((n, i) => `${n}: ${classes.before[i]} before, ${classes.after[i]} after`).join("; ");
  return (
    <figure className={styles.fig}>
      <div className={styles.chart} role="img" aria-label={`Buildings per energy class before and after the engine's recommendation. ${label}`}>
        {classes.names.map((n, i) => (
          <div key={n} className={styles.col}>
            <div className={styles.bars}>
              <motion.span
                className={styles.before}
                initial={{ height: 0 }}
                animate={{ height: `${(classes.before[i]! / max) * 100}%` }}
                transition={{ duration: 0.45, ease: [0.2, 0, 0, 1] }}
              />
              <motion.span
                className={styles.after}
                initial={{ height: 0 }}
                animate={{ height: `${(classes.after[i]! / max) * 100}%` }}
                transition={{ duration: 0.45, delay: 0.1, ease: [0.2, 0, 0, 1] }}
              />
            </div>
            <span className={styles.counts}>
              {classes.before[i]} → {classes.after[i]}
            </span>
            <span className={styles.label} style={{ background: CLASS_VAR[n] }}>
              {n}
            </span>
          </div>
        ))}
      </div>
      <figcaption className={styles.cap}>
        <span className={styles.kb} /> today <span className={styles.ka} /> after the engine's recommended package (true outcome)
      </figcaption>
    </figure>
  );
}
