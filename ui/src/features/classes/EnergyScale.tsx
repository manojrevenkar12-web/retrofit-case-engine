import { CLASS_VAR } from "../../lib/format";
import styles from "./EnergyScale.module.css";

const NAMES = ["A+", "A", "B", "C", "D", "E", "F", "G", "H"];

export function EnergyScale({ today, after }: { today: string; after: string }) {
  return (
    <figure className={styles.fig}>
      <div className={styles.scale} role="img" aria-label={`Energy class today ${today}, after the best package ${after}`}>
        {NAMES.map((n) => (
          <div key={n} className={styles.cell} style={{ background: CLASS_VAR[n] }}>
            <span>{n}</span>
            {n === today ? <b className={styles.today}>today</b> : null}
            {n === after ? <b className={styles.after}>after</b> : null}
          </div>
        ))}
      </div>
      <figcaption className={styles.cap}>Energy class on the certificate's scale (final energy per m² AN).</figcaption>
    </figure>
  );
}
