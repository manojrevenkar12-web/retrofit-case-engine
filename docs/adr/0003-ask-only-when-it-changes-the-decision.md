# 3. Ask the landlord only when it changes the decision

## Context
Every request for a missing document costs days and some landlords never answer.

## Decision
A missing value is estimated from the building type. The engine prices the packages at the low and high end of the
plausible range; only if the best package changes does it ask for the document.

## Consequences
49 requests across 360 held-out buildings; the median case is priced in about a minute.
