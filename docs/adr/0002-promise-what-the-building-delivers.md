# 2. Promise what the building delivers

## Context
A €/m² spreadsheet and calculated demand overstate what a retrofit returns: real costs depend on the building, and
inefficient buildings use far less energy than calculated (the prebound effect), so savings and the rent increase
tenants will accept are smaller than planned.

## Decision
Costs come from a quantile model trained on completed projects (P10, P50, P90). Energy use is modelled with the
prebound effect and calibrated to the bills when they are there. The rent increase counts only what tenants will
pay given their savings.

## Consequences
The gap between the promised and the real investment case falls from about €57k to €13k per building (median, held-out).
The P10-P90 band is still too narrow (71% coverage against 80%), and choosing the best of several estimates still
overpromises on average.
