# V3 offline regression results

Live numerical validation is pending.

- fixture_provenance — passed. 11
- oversized — passed. Oversized prompt records E_CONTEXT_LENGTH on attempt 1 with an actionable message and zero calls.
- truncation — passed. One saved length-cut reply is deduplicated; fake Ollama replay retries only the scoped slew request.
- repetition — passed. Historical tran_slew response contains 20 repetitions; scoped retry records its chunk.
- timeout — passed. Three mocked transport failures retain endpoint, model and attempt; historical agent recovery stays agent_default.
- undriven_vbias — passed. Exact historical response reproduces the undriven-pin error with autofix disabled; normal path logs its repair.
- internal_mirror — passed. Archived five-pin DUT and generated power TB place the internal 160 µA Iref branch on the measured supply.
- psrr_drive — passed. Historical omitted supply excitation triggers the validator; method deck drives only the tested supply copy.
- undefined_measures — passed. Removing local ad_db yields CMRR and PSRR diagnostics with rendered and source lines before simulation.
- gain — passed. Historical DAX90 explicit-map values are 36.4968 dB gain, 3328000 Hz BW and 219900000 Hz UGF.
- slew_invalid — passed. Historical wrong units and synthetic zero/edge-spike measure tables are rejected with specific diagnostics.
- narrow_slew — passed. All four DA cards build in-range and rail decks with separate rising/falling definitions.
- slope_definition — passed. Historical mapped DAX90 peak 219.0 V/µs and same-window average 161.2 V/µs are distinct.
- missing_metrics — passed. Scoped measure validation identifies missing offset/power tests and each absent requested metric.
- power — passed. Saved DAX90 power (146.50 µW) matches supply current × VDD; DAI90 reference draws from the sensed supply.
- drafts — passed. The historical all-draft run has zero model-written passes and six recovered tests; its initiating E_JSON_CUT remains linked.
- changed_identity — passed. Changing DUT, load or bias invalidates the checkpoint key; the old run manifest remains archived.
- pin_map — passed. Archived shuffled DAX90 pin map yields exact declared instance order; duplicate mapping is rejected.
- ambiguity — passed. Auto-card refuses the synthetic unsupported topology and reports low confidence and inconclusive polarity individually.
- icmr — passed. Synthetic auto-card records both no usable ICMR and the failed bias search reason.
- unsupported_formula — passed. Two-stage TSO90 and folded-cascode FCO90 return no estimate with a populated operating-point listing.
- license_unavailable — passed. License preflight failure raises LicenseError before simulator invocation; historical failure status is preserved.
- legacy — passed. Current readers open the October multi-test wrappers with 28 saved entries and the candidate verification votes.
