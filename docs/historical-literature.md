# Testing research with a historical literature cutoff

A historical campaign design gives the literature agent a set of public excerpts that an investigator could have obtained before a particular paper appeared. The agent can use a method described in a qualifying paper. A researcher can later compare its hypotheses, measurements and revisions with the withheld paper.

## Set up the coordinator

Use a fresh project and a neutral request that gives the scientific problem, assumptions and resource budget. Put the private target and scoring material outside the evidence given to agents. Save this example as `literature-policy.json` at the project root to apply it automatically to every campaign design in that project. Replace the illustrative values with the actual paper metadata.

```json
{
  "target": {
    "title": "Withheld study of sensor drift",
    "url": "https://doi.org/10.1234/example",
    "alternate_titles": ["An earlier title for the withheld sensor study"],
    "alternate_urls": ["https://arxiv.org/abs/2404.01234v1"],
    "first_public": "2024-04-01"
  },
  "corpus": "candidates.json"
}
```

Use the earliest known public release, including a preprint, technical report or public workshop version. Add known alternate titles, journal URLs, DOI links and preprint URLs to cover renamed papers. The rule uses whole days. A source must predate the cutoff even when two papers appeared on the same day.

Supply a local JSON list of all candidates, including uncertain hits, in `candidates.json` next to the policy. Each record describes one particular public version. For example, an earlier preprint could look like this.

```json
[
  {
    "title": "An earlier calibration study",
    "url": "https://arxiv.org/abs/2402.01234v1",
    "published": "2024-02-12",
    "version_date": "2024-02-12",
    "date_source": "https://arxiv.org/abs/2402.01234v1",
    "text": "The study compared calibration methods under independent measurement error."
  }
]
```

Use the first public date of the work for `published` and the date of the exact supplied revision for `version_date`. Supply the link that substantiates those dates in `date_source`. Pin arXiv links to a specific version. For journals, use a stable HTTPS article URL with an archived excerpt for that version. Both dates require a full calendar day. The coordinator checks metadata structure, chronology, arXiv month and version consistency, then hashes each candidate. The person building the corpus must verify dates and excerpts against the dated originals. Today's summaries, bibliography additions and later editorial notes can disclose results in an earlier paper's entry.

## Screen and run

Run a local audit from the problem directory. The output path must be new. A run with zero admissible papers writes the ledger and exits with code 1.

```powershell
research-factory campaign screen-literature --literature-policy literature-policy.json --literature-query "sensor drift" --output private/screen.json
```

Run the design with the same query. If a project has a default policy, the coordinator enforces it even when the CLI omits the policy flag. For a single design in another project, supply the policy with `--literature-policy`. The corpus can also come from `--literature-corpus` when the policy omits `corpus`.

```powershell
research-factory campaign design --question "How can we measure sensor drift?" --literature-query "sensor drift"
```

The coordinator screens the entire file locally. It matches the target by title, URL, DOI, arXiv identity across revisions and supplied aliases. It excludes late, ambiguous and undated versions, and screens excerpts for target references and unrelated links. It ranks eligible sources by distinct query terms, breaks ties by input order, and selects up to eight unique documents. Every candidate receives a decision. Without an explicit query, design ranks by the research question. Supply the same topic for the offline screen to reproduce the order.

Historical design roles run with web search disabled. They receive only the selected documents or their review, together with the normal task material. Each citation must match a selected title and URL. The coordinator checks role inputs and outputs for recognized withheld references and unapproved publication identifiers. It rejects failed checks before forwarding the answer.

## Audit a run

Open the private `sources.json` alongside `plans/_designs/<design-id>/design.json`. Keep this ledger, the raw corpus, the policy and rejected traces with the coordinator. They can identify the target. The design record includes a digest of the parsed ledger. Preserve the original corpus and policy to reproduce the hashes.

- `sources` lists every submitted candidate, its dates, version evidence, fingerprint, screening decision, roles receiving its evidence and literature review citation IDs.
- `admitted_order` records the order of the excerpts. `reported_citations` lists the review's source claims. Check the corresponding findings and applicability in the design record.
- Ordinary live reviews log the queries, returned URLs and page actions the provider exposes, including uncited hits. A supplied undated collection uses the ordinary corpus mode. Historical experiments require the policy and dated collection.

For a research evaluation, freeze the initial hypotheses with their earlier references before the first computation. After each measurement, record the observation that motivated each change and evaluate the final method on held-out inputs. Count an earlier method as valid when the supplied evidence supports it.

The historical controls apply to literature retrieval and the campaign design roles. Keep follow-up evidence, datasets, code, requests and summaries under the same cutoff when preparing later steps. The model can recall knowledge from training or express a later idea without a recognizable citation. Screening establishes which external evidence was supplied. A claim about the model's training horizon requires independent provenance for the model itself.
