# Labelling task (blind)
You will read /home/claude/drift/v02_validation/labeller_input/blind_input.jsonl: 120 items, each with the first-version abstract (v1_abstract)
and the latest-version abstract (latest_abstract) of one scientific preprint.

For each item answer one question: **Was a substantive claim, result or number removed or changed between v1 and the latest abstract?**
- "yes": a claim, finding, result, number, conclusion or scope statement was removed, reversed, weakened, strengthened or changed in value.
- "no": the abstracts are identical, or differ only in wording, style, grammar, ordering, added context or added detail that leaves every earlier claim and number standing.
Judge only from the two texts. Do not use the web, tools other than reading this file and writing your output, or any other file.

Write /home/claude/drift/v02_validation/labels_out/<YOUR_FILE> as CSV with header `item,label,reason` (label = yes/no; reason = at most 15 words).
