# Zeus p_hold for the v0.3 validation test (PROTOCOL A5)
Claim id: p1-m13-v03-validation
p_hold: 0.60
Basis: on the v0.2 validation sample a one-line magnitude baseline already reached 29/33 and 6/87; v0.3 adds a
cleaner (which removes the token noise behind every v0.2 false alarm) and claim atoms that see one-word changes, and
picks its threshold by cross-validation on 200 labelled papers. Risks: a fitted scorer can overfit 200 papers;
the threshold rule (held-out false-alarm <= 0.12) may give up recall; LLM labels drift between samples; with about 95
positives, a true recall of 0.83 still fails about a quarter of the time.
Written before the v0.3 build, the sample draw, the Kill Swarm card and forecast, and any run. The commit time of this
file is the record of when it was written (it is also copied into claude/Zeus_Calibration_Log.md).
