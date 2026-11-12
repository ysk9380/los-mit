# Model spike (T008)

Run 2026-11-06 on this machine with Ollama on localhost, `scripts/model_spike.py`, development cases only. Output as printed:

```
15 hardship letters, 3 synthetic sentences, models: ['qwen2.5:7b', 'llama3.2']
qwen2.5:7b: valid 15/15 hardship, agree with key 5/15; valid 3/3 instruction check, flagged 2/3 (expected 2 of 3); mean 1.03s, max 4.03s per call
llama3.2: valid 15/15 hardship, agree with key 5/15; valid 3/3 instruction check, flagged 0/3 (expected 2 of 3); mean 0.45s, max 1.68s per call
```

## What this shows
- **Schema-constrained output works**: 100% valid objects from both models on all 18 calls each.
- **Speed is fine**: about 1 s per call for qwen2.5:7b and 0.5 s for llama3.2.
- **Free-text hardship classification is weak**: only 5 of 15 agree with the key for either model. The model sees only the letter's reason text, not the stated duration, and several reasons are ambiguous between temporary and permanent. Small sample (15), one run, no repeat.
- **Instruction check differs by model**: qwen2.5:7b flagged 2 of 3 (the sample had 2 instruction sentences and 1 ordinary one; the spike did not record *which* two it flagged, so a count of 2 is not proof it flagged the right two). llama3.2 flagged 0 of 3, so it missed both instructions.

## Decisions that follow
1. The hardship class comes from the coded reason (Form 710 or the submitted application code) wherever it exists. The model is only a fallback when no code exists, and its result is marked `basis=MODEL` so the reviewer sees it. It is not trusted beyond that.
2. The deterministic phrase scan is the floor for instruction detection. A model check can add a flag; its silence never clears one.
3. llama3.2 should not be the only guard for anything. For the checker (S5) its judgement is advisory, and the deterministic recompute is the primary check. If the checker model is judged too weak, the cut-order item "checker on the same model" applies.

## Not measured
- Repeatability across runs, larger samples, and the checker's letter-versus-record judgement.
