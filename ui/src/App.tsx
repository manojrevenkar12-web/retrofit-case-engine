import { EmptyState, ErrorState, Section, Skeleton } from "./components/States";
import { CaseStory } from "./features/case/CaseStory";
import { ClassShift } from "./features/classes/ClassShift";
import { Ablations } from "./features/outcomes/Ablations";
import { Headline } from "./features/outcomes/Headline";
import { Quotes } from "./features/quotes/Quotes";
import { Rules } from "./features/rules/Rules";
import { int } from "./lib/format";
import type { Snapshot } from "./lib/types";
import { useSnapshot } from "./lib/useSnapshot";
import styles from "./App.module.css";

export function App() {
  const s = useSnapshot();
  return (
    <main className={styles.page}>
      <header className={styles.head}>
        <p className={styles.kicker}>Retrofit case engine</p>
        <h1>From a landlord's documents to an investment case you can keep</h1>
        <p className={styles.lede}>
          A certificate, three years of bills, a floor plan and phone photos go in. A priced, cited recommendation comes out, under the
          rules in force since July 2026.
        </p>
      </header>
      {s.state === "loading" ? <Skeleton lines={5} tall /> : null}
      {s.state === "error" ? <ErrorState message={s.message} onRetry={s.retry} /> : null}
      {s.state === "ready" ? <Body data={s.data} /> : null}
    </main>
  );
}

function Body({ data }: { data: Snapshot }) {
  return (
    <>
      {data.stories.length ? (
        <CaseStory stories={data.stories} />
      ) : (
        <EmptyState title="No example building in this run">Run the held-out seeds, then write the snapshot again.</EmptyState>
      )}
      <Section
        id="headline"
        title="Three ways to make the case"
        lede={`${data.portfolios} simulated portfolios, ${int(data.buildings)} buildings, held-out seeds run once. Same documents, same truth.`}
      >
        <Headline designs={data.designs} />
      </Section>
      <Section id="classes" title="Where the recommended packages take the buildings">
        <ClassShift classes={data.classes} />
      </Section>
      <Section id="parts" title="What each part of the engine is worth" lede="The engine with one part removed at a time.">
        <Ablations designs={data.designs} />
      </Section>
      <Section id="quotes" title="Contractor quotes" lede="One quote per recommended package; a third carry a planted problem.">
        <Quotes quotes={data.quotes} />
      </Section>
      <Section id="rules" title="Questions about the 2026 rules" lede="GModG, BEG EM, §559 and §559e BGB, the CO2 cost split. English and German.">
        <Rules rag={data.rag} />
      </Section>
      <footer className={styles.foot}>
        Simulated buildings, documents, model errors, costs and quotes; settings in <code>config/</code>, config <code>{data.config_hash}</code>.
        Rules paraphrased from cited sources as of December 2026. The real model client is tested against a mocked API.
      </footer>
    </>
  );
}
