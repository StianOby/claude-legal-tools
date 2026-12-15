# Could State A bring State B before the Tribunal?

Article numbers are UNCLOS unless another instrument is named. Work through the
steps in order. Quote each declaration word for word: paraphrase changes its
effect. `jurisdiction` and the depositary give the facts; the conclusion is your
assessment, so show how you reach it.

**[Reading]** marks a point that is this file's interpretation, not something the
Convention, a declaration or a cited decision says outright. If your answer relies on
one, present it as an interpretation, with the text it rests on. The same goes for every
interpretation of your own.

First settle what the question is about. Who is the applicant, what is the
dispute (delimitation, a detained ship, fisheries in an EEZ, pollution, military
activities, sovereignty), and does the user want a judgment on the merits, prompt
release or provisional measures? If the user has not named a dispute, give the
general position and say for which kinds of dispute it changes.

## 1. Collect the texts

```bash
python3 {SKILL_DIR}/scripts/itlos.py jurisdiction "<applicant>" "<respondent>"
```

Then check the depositary. Run `status XXI-6` with the `untc` skill and search the
`status_txt` file it prints:

```bash
grep -n -A2 "^Norway" <status_txt>                     # participant table
grep -n -A60 "^NORWAY" <status_txt>                    # all its declarations, in capitals
grep -n -i -B4 -A3 "withdr" <status_txt>               # endnotes: withdrawn declarations
```

- **Parties.** In the table, a single date without a letter is a signature only: that
  State is not a party. The second date, or a date with `a`, `c` or `d`, makes it one.
  For a State that joins now, the Convention enters into force on the 30th day
  after the deposit (article 308(2)).
- **Withdrawals** stand only in the endnotes, not under the State's name.
- The names differ a little ("ST. VINCENT AND THE GRENADINES").
- A statement that a State "reserves the right" to make declarations under articles
  287 and 298, or "shall, at an appropriate time," make them, is not a declaration.
- If the two sources differ, the depositary counts. If you could not check it,
  say so in the answer, with the date of the Tribunal's page as you read it.

If a State is not a party to UNCLOS, go to step 6.

## 2. Is there a dispute that UNCLOS covers?

Article 288(1) gives jurisdiction over disputes "concerning the interpretation
or application of this Convention".

- A dispute that requires a decision on sovereignty over land territory is
  outside it: *Mauritius/Maldives*, Preliminary Objections (`para 28 110 --match preliminary --type judgment`).
- The facts must be linked to provisions that can sustain the claim: *Louisa*
  (`para 18 99 --type judgment`).
- Breaches of other treaties are not covered as such: *Heroic Idun (No. 2)* (`para 32 143-144 --type judgment`).

## 3. Have both accepted the Tribunal? (article 287)

| Applicant and respondent | Result |
|---|---|
| Both accept the Tribunal, for this dispute | The Tribunal (287(4)) |
| They share another procedure, but not the Tribunal | That procedure, not the Tribunal (287(4)) |
| They share no procedure | Annex VII arbitration (287(5)) |
| One has no declaration covering the dispute | Annex VII arbitration: that State is deemed to have accepted it (287(3)), so it is the only procedure both can share |

In every row the parties can agree otherwise (step 7).

Read the texts for these traps:

- **Limited declarations.** Some cover one dispute (Bangladesh, Nigeria, Panama) or
  one kind of dispute (Saint Vincent and the Grenadines: arrest or detention of its
  vessels). The Tribunal has jurisdiction only as far as the two declarations
  coincide, so the narrower one decides: *Louisa* (`para 18 79-84 --type judgment`),
  *Norstar*, Preliminary Objections (`para 25 58 --match preliminary --type judgment`).
- **Prompt release only.** Belarus, the Russian Federation and Ukraine recognise the
  Tribunal only for article 292.
- **Refusals.** Cuba and Guinea-Bissau only say that they do not accept the ICJ. **[Reading]**
  That chooses no procedure, so article 287(3) applies to them.
- **Annex VIII** special arbitration covers only fisheries, the marine environment,
  marine scientific research and navigation.
- **Several forums in common.** The Convention does not say which one prevails when the
  States share more than one, or rank them differently. **[Reading]** Say that this is open. Some
  declarations address it (Italy; the Netherlands, for which the ICJ alone counts
  if the other State has chosen both without precedence).
- **Conditions** such as "in the absence of any other peaceful means": quote them.

**Timing.** The declarations must be in force when proceedings are instituted:
*Bangladesh/Myanmar* (`para 16 47 --type judgment`). An applicant can make its
declaration immediately before filing (*Louisa*, para. 79). So when only the
respondent has accepted the Tribunal, the answer is "not today, but the applicant
can change that alone, by depositing a declaration that accepts the Tribunal"
(if steps 2, 4 and 5 are met). The
reverse does not hold: nothing the applicant does replaces the respondent's
acceptance. A revocation takes effect three months after its
deposit (287(6)) and does not affect pending proceedings (287(7)).

## 4. Is the dispute excluded? (articles 297 and 298)

**Article 297, for every State.** A coastal State need not accept binding settlement
of disputes about its sovereign rights over living resources in its EEZ (297(3)(a)),
or about its discretion over marine scientific research (297(2)(a)). Disputes
about navigation, overflight, cables and pipelines, and certain environmental rules
are not excluded (297(1)). Some excluded disputes can go to compulsory conciliation.

**Article 298, only for States that have declared it.** (a) delimitation under
articles 15, 74 and 83, and historic bays or titles; (b) military activities, and law
enforcement related to what 297(2) and (3) exclude; (c) matters before the Security
Council.

- **Which procedures does it exclude?** Many declarations exclude all of section 2.
  Others exclude only arbitration: Norway, Denmark and Slovenia "an arbitral tribunal
  constituted in accordance with Annex VII"; Angola and the Democratic Republic of the
  Congo the procedure in 287(1)(c); Congo Annexes VII and VIII. **[Reading]** Those leave
  the Tribunal open if both States have accepted it: article 298(1) lets a State exclude
  "any one or more of the procedures".
- **It works both ways.** A State cannot bring a dispute in a category it has itself
  excepted without the other State's consent (298(3)). So check the
  applicant's declaration too.
- **Law enforcement** is narrower than it sounds: it applies prima facie only to what
  297(2) and (3) exclude (*Arctic Sunrise*, Order of 22 November 2013, para. 45).
  Whether an activity is military is judged objectively, not by the type of ship or a
  party's label (*Three Ukrainian naval vessels*, Order of 25 May 2019, paras. 64-66).
- An excluded delimitation dispute can still go to compulsory conciliation, if it
  arose after the Convention entered into force and does not involve
  unsettled land sovereignty (298(1)(a)(i)).

## 5. What else must be met?

- An agreed means of settlement that excludes further procedure (article 281), or an
  agreement that sends this dispute to another binding procedure (article 282),
  displaces the Tribunal. Between two EU member States, also consider Article 344 TFEU
  and *Commission v Ireland (MOX Plant)*, C-459/03 (`eurlex` skill).
- An exchange of views before filing (article 283); it does not have to be a
  negotiation on the substance: *Norstar*, Preliminary Objections (`para 25 208-213 --match preliminary --type judgment`).
- Local remedies, where international law requires them (article 295).

## 6. Routes that do not need both declarations

Check these before answering "no":

- **Prompt release (article 292).** The flag State can apply to the Tribunal if a State
  Party has detained its ship and has allegedly not complied with the rules on
  release on a reasonable bond, and the parties have not agreed on a court within 10
  days of the detention. No article 287 declaration is needed, but both must be
  parties. It decides only the release.
- **Provisional measures (article 290(5)).** If the dispute goes to Annex VII
  arbitration, the Tribunal can order measures until the arbitral tribunal is
  constituted, if the parties have not agreed on another court within two weeks. The
  arbitral tribunal must prima facie have jurisdiction, so steps 2 to 5 still matter.
- **Deep seabed (articles 187 and 188).** Disputes between States Parties about Part XI go to the
  Seabed Disputes Chamber, whatever the article 287 declarations say (287(2)).
- **Another agreement (article 288(2); Annex VI, articles 21 and 22).** `jurisdiction` prints
  the listed agreements that name both States; `agreements` lists the multilateral
  ones. Read the clause: being on the list does not mean that one State can file alone
  (some only refer to "peaceful means" or to agreement). The Fish Stocks
  Agreement applies Part XV also to States that are not parties to UNCLOS, and they can
  choose a forum under its article 30(4). Check its parties and declarations with `untc`
  (`status XXI-7`).

## 7. Agreement between the parties

Two States can always agree to go to the Tribunal or a special chamber (287(4)-(5), 299;
Annex VI, article 15(2)). Several of its cases came that way, often after arbitration
had started: *SAIGA (No. 2)* (`para 2 43 --type judgment`), *Virginia G*,
*Ghana/Côte d'Ivoire*, *Mauritius/Maldives*, *Heroic Idun (No. 2)*. The agreement can also limit the dispute.

## 8. Answer

Start with the conclusion in one or two sentences, worded as an assessment ("The
Tribunal would probably have jurisdiction, because ..."), never as a bare yes or no:
jurisdiction is for the Tribunal itself to decide (article 288(4)). Then three parts,
with these headings in the user's language:

1. **What the sources say.** Only what you have read in this session: whether both are
   parties, the declarations quoted, the articles and paragraphs relied on, each with its
   link, and the date you checked it. No evaluation here. "No declaration" means that
   none was found on the pages you name.
2. **Suggested interpretation.** How the steps lead to the conclusion, which points are
   interpretation, and any reasonable opposing view. Whether A could change the result
   alone. If not the Tribunal, which procedure: the ICJ, Annex VII or Annex VIII
   arbitration, conciliation, or none. For the ICJ under its own optional clause, use
   the `icj` skill.
3. **Uncertain or not checked.** Open legal questions, facts assumed about the dispute,
   and every check you did not or could not make (the depositary, withdrawals,
   other agreements between the two).

For a short question each part can be a line or two, but keep them apart. Quote the articles from the Convention's text (`untc`,
`text XXI-6`), not from this file.

## Examples

These show the method. The declarations can change, so read them again. The outcomes are
**[Reading]**s: suggested results of the steps, not decided cases.

- **Angola v. Democratic Republic of the Congo, maritime boundary.** Both choose the
  Tribunal. Both have article 298 declarations on delimitation, but only against the
  procedure in 287(1)(c), Annex VII arbitration. The Tribunal is open.
- **Norway v. Iceland.** Norway has chosen only the ICJ; Iceland the Tribunal, the ICJ and
  Annex VII, in that order. What they share is the ICJ, so the dispute goes there (287(4)),
  not to the Tribunal. Norway could add the Tribunal by a new declaration.
- **Norway v. a party without declarations.** No common procedure, so Annex VII (287(5)), with
  the Tribunal available for provisional measures (290(5)). But Norway does not accept Annex
  VII for the categories in article 298, so for a delimitation dispute no compulsory binding
  procedure is left.
- **A party without declarations v. Tanzania.** Tanzania accepts the Tribunal without an
  article 298 declaration. The applicant must first deposit its own declaration.
