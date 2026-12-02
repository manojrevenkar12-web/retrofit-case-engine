export const eur = (x: number) => `${x < 0 ? "−" : ""}€${Math.abs(Math.round(x)).toLocaleString("en-GB")}`;
export const keur = (x: number) => `${x < 0 ? "−" : ""}€${(Math.abs(x) / 1000).toFixed(0)}k`;
export const pct = (x: number) => `${Math.round(x * 100)}%`;
export const int = (x: number) => Math.round(x).toLocaleString("en-GB");

export function hours(h: number): string {
  if (h < 1) return `${Math.max(1, Math.round(h * 60))} min`;
  if (h < 48) return `${Math.round(h)} h`;
  return `${Math.round(h / 24)} days`;
}

export const MEASURE: Record<string, string> = {
  facade: "facade insulation",
  roof: "roof insulation",
  basement: "basement ceiling",
  windows: "new windows",
  heat_pump: "heat pump",
};
export const pkg = (p: string[]) => (p.length ? p.map((m) => MEASURE[m] ?? m).join(" + ") : "do nothing");

export const DESIGN: Record<string, string> = {
  status_quo: "Consultant + spreadsheet",
  llm_alone: "One model call",
  engine: "This engine",
  no_cross_checks: "Engine, no cross-checks",
  no_evidence_rule: "Engine, no evidence rule",
  no_cost_model: "Engine, planning-table prices",
  no_bill_calibration: "Engine, no bill calibration",
  fast_model_only: "Engine, fast model only",
  rules_from_model_memory: "Engine, rules from model memory",
};

export const CLASS_VAR: Record<string, string> = {
  "A+": "var(--cls-ap)", A: "var(--cls-a)", B: "var(--cls-b)", C: "var(--cls-c)", D: "var(--cls-d)",
  E: "var(--cls-e)", F: "var(--cls-f)", G: "var(--cls-g)", H: "var(--cls-h)",
};

export const DOC: Record<string, string> = {
  energy_certificate: "Energy certificate",
  utility_bills: "Utility bills",
  floor_plan: "Floor plan",
  photos: "Phone photos",
};
export const FIELD: Record<string, string> = {
  year_built: "Built",
  units: "Flats",
  floors: "Storeys",
  living_area: "Area",
  heating: "Heating",
  heating_age: "Boiler age",
  final_kwh_m2: "Energy",
  annual_kwh: "Yearly use",
  windows_done: "Windows renewed",
  roof_done: "Roof insulated",
  facade_done: "Facade insulated",
};
