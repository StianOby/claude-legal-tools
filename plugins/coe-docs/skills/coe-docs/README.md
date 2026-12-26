# coe-docs

Lets Claude find and quote two kinds of Council of Europe texts, live from the Council's own search and document store:

- **the Venice Commission** (European Commission for Democracy through Law): opinions on States' laws and constitutions, amicus
  curiae briefs, reports and guidelines such as the Rule of Law Checklist;
- **the Committee of Ministers**: recommendations to the member States since 1979, such as the European Prison Rules, with their
  explanatory memoranda, and older resolutions.

It can

- list and search by State, type, title and year, or in the full text,
- give paragraphs and rules on request ("para. 44 of CDL-AD(2016)007", "rule 60.6 of the European Prison Rules"),
- tell whether a later recommendation replaces an older one, with the sentence that says so,
- tell adopted texts from drafts, compilations and the texts the Commission was asked about.

Quick test:

```bash
python3 scripts/coe_docs.py list --state Poland --since 2024
python3 scripts/coe_docs.py para "CDL-AD(2016)007" 44
python3 scripts/coe_docs.py para "Rec(2006)2-rev" 60.6
python3 scripts/coe_docs.py get "Rec(94)12"
```

Reports of the CPT, ECRI, GRECO and the other monitoring bodies are in the `coe-monitoring` skill.
