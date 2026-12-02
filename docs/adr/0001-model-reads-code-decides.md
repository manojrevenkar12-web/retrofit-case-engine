# 1. The model reads, code decides

## Context
A multimodal model can read a certificate, a bill and a floor plan in one call and recommend a package. It also
takes usable area (AN) as living area, reads cubic metres as kWh, fills in fields the documents do not show, and
applies the rules it learned before the July 2026 reform.

## Decision
The model returns each field as printed, with unit, location and confidence, through a forced tool call. Code
converts units, cross-checks fields read from two documents, prices packages and applies the rule book. Readings
without a location are dropped.

## Consequences
In the simulation, one model call reads 38% of fields wrong and invents values; the engine reads 93% right and
cites every value. Model cost per case is about half, because the strong model is used only for re-reads.
