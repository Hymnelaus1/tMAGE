# turnoff.md (written 2026-12-02, stopped on purpose to save tokens)

## Done this session
* Log of the week: `docs/38_Weekly_Breakage_Log_2026-12-02.md` (sections 1-4 = breakages, failure taxonomy P1-P9).
* New `engine/autofix.py` (deterministic repairs of recurring model mistakes) and hooks in `engine/pipeline.py`
  (`autofix_stimulus()` called at the top of `check_stimulus`; `fix_measure` called at the top of `check_measure`; DA90 only; every repair logged as `autofix <test>: ...`, code AUTOFIX).
  Repairs: vbias DC source/rewire per DUT copy, PSRR `AC 1`, tran_slew follower wiring + card pulse + missing PULSE + 0 V output clamp removal + cder/vder sensor, duplicate element rename, repeated .op/.ac drop, parallel DC source drop, .print/.plot/.probe strip, `max deriv(v(out))` -> `par('i(vder)/1e-15') from=20n to=100n`.
* Offline test on 29 real stimulus replies from old runs (script: scratchpad `t_autofix.py`): validator errors 132 -> 7. Remaining 7 are unfixable (empty reply, missing DUT instance, v5 5-pin replies vs 6-pin card test artifact).
* Backups: `~/tmage-version-backups/*postproc-fixes-once` and `*postproc-fixes-sonra`.

## NOT done / not verified
* No live DA-lab run with autofix yet. HSPICE acceptance of the repaired decks (esp. twin-DUT cmrr/psrr: model's cmrr deck is semantically wrong, copy 2 not common-mode) is unproven; autofix only removes syntax/validator errors.
* Not committed (user commits; no Claude attribution in git).
* P2 (JSON cut-off loops) and P8 (omitted tests) untouched; retry v2 validation (`scripts/retry_replay.py`) still pending.
* v5_mirror still never run end to end with `rag.prompt=v5`.
* Autofix is DA90-only and its 6-pin vbias logic is skipped for the 5-pin v5 card (no vbias pin).

## Next steps (in order)
1. Run one DA lab check (config v4_cards_books, qwen3:8b), grep `autofix` in `runs/<id>/logs/run.log`, and see how many tests now come from the model instead of the draft (report section "Model contribution").
2. If cmrr/psrr still fall to draft: read their HSPICE errors in run.log and extend autofix (twin DUT semantics: copy 2 inputs tied together with ac 1).
3. Run v5_mirror, 3 repeats, compare SR with golden (148.95 V/us, tol 5%).
4. Then commit.
