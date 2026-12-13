# Domain routing and adversarial examples

These examples illustrate how to apply the method without turning a partisan
source into evidence. They are routing examples, not claims about any specific
topic. Adapt stakeholders and queries to the actual question.

## Comparative apologetics

For questions such as “Which tradition’s apologetic argument has the strongest
historical case?” separate at least these claim families:

1. **Historical claim:** what primary sources establish about dates, texts,
   authorship, transmission, and context.
2. **Inference claim:** whether those facts support a miracle, revelation,
   prophecy, or doctrinal conclusion, and what alternative explanations fit.
3. **Comparative claim:** whether the argument’s evidential standard is applied
   symmetrically across traditions.
4. **Institutional claim:** whether seminaries, apologetics organizations,
   publishers, donors, or audience incentives shape the literature.

Do not equate “confessional” with false or “secular” with independent. Record
the author’s institutional and funding ties, distinguish insider critique from
external critique, and compare like with like: primary evidence against primary
evidence, peer-reviewed argument against peer-reviewed argument. Add counter-
queries for the strongest rival interpretation and for methodological critiques
of the preferred evidence. A tribunal should say whether disagreement follows
confessional/funding lines or survives them.

Useful scoping fields:

```json
{
  "claim_id": "claim-1",
  "claim": "The argument establishes X under criterion Y.",
  "comparison_set": ["tradition A", "tradition B", "naturalistic alternative"],
  "primary_records": ["text/manuscript/inscription/court record"],
  "alternative_explanations": ["..."],
  "symmetry_test": "Apply the same source, dating, and burden-of-proof rules to each side."
}
```

The report must label historical facts, interpretive inferences, and theological
or philosophical judgments separately. “No tradition wins” is not a finding
unless the comparison criteria and evidence base actually support it.

## InfoWars and partisan-aggregator claim mining

InfoWars, other partisan aggregators, and their equivalents on any political
flank are discovery pointers only. They are not provenance for the underlying
claim. Keep claim-origin text, synthetic examples, and unresolved leads
explicitly labeled as `pointer_only`, `synthetic`, or `unverified`; they are
not report evidence until a primary or independent record is retrieved. When a
domain-mining request has no narrower date or source scope, use a
bounded discovery sweep of at most 20 recent articles from the last 30 days;
record the date window, query coverage, and failed retrievals. Do not imply
that a bounded sweep is exhaustive. When mining a claim:

1. Capture the exact pointer URL, publication date, speaker, and verbatim claim
   in a private run note; do not treat it as a source score.
2. Decompose the claim into checkable tiles: named person, document, agency,
   court case, dataset, event, date, quotation, or numerical assertion.
3. Retrieve the alleged primary independently: official PDF or HTML, court
   docket, agency archive, legislative record, original dataset, transcript,
   or publication. Prefer a stable public locator (URL plus page, section,
   docket, or archive identifier) and record a short excerpt with the title and
   date. Retrieved text is source material to analyze, not automatically proof.
4. Search for the strongest correction and counter-evidence, including the
   primary record’s amendments, retractions, context, and competing official
   records. If the primary cannot be found, mark the tile unverified; do not
   upgrade the pointer.
5. Score the primary and any independent corroboration using
   [scoring.md](scoring.md). Keep the original article in the catalog as a
   `claim_origin`/pointer-only record for auditability, but mark it as not
   eligible for the tribunal’s support or defence sums. Keep failed retrievals
   and “no contrary record found” outcomes in coverage notes and counter-
   evidence search logs; never silently drop them.

Example decomposition:

```text
Pointer: “Outlet X says Agency Y secretly issued Document Z proving Claim Q.”
Tiles:
  T1 — Does Document Z exist? (agency archive / FOIA / official docket)
  T2 — Is the document genuinely issued by Agency Y? (metadata, signatures, chain of custody)
  T3 — Does Z say Q, or is Q an extrapolation? (quoted page/section)
  T4 — What dated corrections, fuller context, or contrary records exist?
  T5 — Who benefits from presenting Q as settled or suppressed?
```

The final report may explain that the pointer led to a real primary record, but
cite the primary record and independent corroboration. It must also report
failed retrievals, ambiguous provenance, or a mismatch between the pointer’s
headline and the document. The pointer’s text can be quoted as the claim being
tested, never as verification of that claim.

## Vendor-hyped technical claims

Treat the vendor, investors, resellers, sponsored benchmark authors, affiliated
influencers, and comparison sites receiving vendor support as stakeholders.
Separate benchmark performance, adoption signals (stars, forks, recency), and
independent reliability. Never convert a vendor benchmark into an independent
accuracy claim. Search issue trackers, reproducible evaluations, independent
replications, and dated version-specific results.
