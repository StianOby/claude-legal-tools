# 6) Check Norwegian statutes and regulations
Use the /lovdata-api skill for Norwegian statutes and regulations in force: it is the only tool for current law, and it is free. It holds *only* current consolidated text, so two kinds of reference must go to the /lovdata-pro skill instead:
- a repealed act (straffeloven 1902, the 1918 avtalelov before its amendments, an older forskrift), which lovdata-api does not have at all;
- a provision cited as it read at a given time ("§ 5 slik den lød før lovendringen i 2015", a case decided under the old wording), which needs the historical version, not today's.

**Grunnloven** is on lovdata.no in both bokmål and nynorsk, under the same DokID: `get` returns bokmål, `get --nn` nynorsk. Compare a quotation with the written form the manuscript quotes — fetch the nynorsk text for a nynorsk quotation — and do not flag the author's choice of form, or a difference that only reflects it, as "Quotation not verbatim".

lovdata-api runs through its local route (see that skill): its first `update` downloads Lovdata's data into the local shell in about 10–20 s; later lookups in the same session are instant. Run the `get` lookups for all §6 rows in that local shell. No connected folder → stop and ask for one (see **Local shell** in SKILL.md, §1); never check §6 rows from another source instead.

Check the reference against the version the author cites. If the current text has changed since, the reference may still be correct for its date; flag it as "Outdated/superseded source" only if the manuscript presents the old text as current law. If there is something you cannot find with either tool, write "source unavailable" in the "checked" column. Do not search the web.
