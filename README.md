# openEHR Medication Order Implementation Guide

A demonstration Implementation Guide that publishes an **openEHR use case with the HL7 FHIR IG Publisher**, following the approach of the HL7 FHIR Infrastructure "openEHR IG in HL7 IG publisher" initiative ([openehr-fhir](https://github.com/openehr-fhir)).

The content is the CISTEC inpatient medication order template `cistec.openehr.medication_order.v1` (CISTEC AG, Hendrik Heiser), which consists of a medication order (INSTRUCTION) and its status (ACTION), built from openEHR CKM and CISTEC archetypes.

**Live IG:** https://syntaric.github.io/openehr-ig-medication-management/

| | |
|---|---|
| Package id | `hl7.fhir.uv.openehr-medication-order` |
| Canonical | `http://hl7.org/fhir/uv/openehr-medication-order` |
| FHIR version | R5 (5.0.0), required by `openehr.base` |
| Depends on | `openehr.base#0.1.0-snapshot` |
| IG template | `openehr.fhir.template#current` |

## Repository layout

```
.github/workflows/build-ig.yml   CI: build with the IG Publisher, deploy to GitHub Pages
ig.ini                           IG Publisher entry point
_updatePublisher.sh              download publisher.jar into input-cache/
_genonce.sh                      build the IG once
scripts/FilesetToMarkmap.py      generate the template mind map (input/images/template-mindmap.html + .js)
scripts/LinkTypesToBaseIG.py     after the build: link RM types to the openEHR base FHIR IG
input/
  openehr-medication-order.xml        ImplementationGuide resource
  archetypes/*.adl               ADL 1.4 archetypes, loaded as logical models
  templates/*.json               Archetype Designer web template, loaded as a WebTemplate
  images/                        files copied verbatim to the site: the OPT, the ADLs
                                 the publisher cannot load yet (downloads only) and
                                 the generated mind map
  includes/menu.xml              site menu
  includes/fragment-base-navtabs.html
                                 copy of the IG template's resource tabs, plus a
                                 Mind map tab on the WebTemplate page
  includes/example-*.json        FLAT composition examples, shown on the Examples page
  pagecontent/*.md               narrative pages, and the WebTemplate's Mind map tab
  ignoreWarnings.txt             intentionally empty (no suppressed QA messages)
```

## Building locally

Requirements: Java 17+ (21 recommended), [Jekyll](https://jekyllrb.com/) and network access for the first build (packages and the terminology server).

```bash
./_updatePublisher.sh          # once, or to update the publisher; optional arg: release tag
./_genonce.sh                  # builds into output/; open output/index.html
```

After the publisher finishes, `_genonce.sh` (and the CI workflow) runs `scripts/LinkTypesToBaseIG.py`. The publisher links RM types such as `DV_TEXT` or `CLUSTER` to specifications.openehr.org, because that is the `web-source` of each type in `openehr.base`. The script points these links to the type's page in the [openEHR base FHIR IG](https://build.fhir.org/ig/FHIR/openehr-base-ig/en/) instead (`--base-url` changes the target). It also fixes the broken `?sd-src?#…` links that the publisher writes for unresolved canonicals such as `…/DV_TEXT`. It needs Python 3 (standard library only).

The QA report is in `output/qa.html`. Most QA errors come from the draft openEHR support in the publisher and the `openehr.base` package. They are explained on the Known Issues page of the IG.

## Publishing (GitHub Pages)

Every push to `main` builds the IG and deploys `output/` to GitHub Pages. Pull requests are built but not deployed. The workflow uses `actions/upload-pages-artifact` and `actions/deploy-pages`; no `gh-pages` branch is involved.

**One-time setup:** in the GitHub repository, go to *Settings → Pages → Build and deployment → Source* and select **GitHub Actions**.

The publisher version is set by `PUBLISHER_VERSION` in the workflow (`latest` by default, or a release tag such as `3.0.1`). The job summary of each run shows the QA error, warning and hint counts. The QA report is attached as the `qa-report` artifact.

## Updating the template

1. In Archetype Designer, export the template `cistec.openehr.medication_order.v1`:
   - **Web template** (JSON): save as `input/templates/cistec.openehr.medication_order.v1.json`.
   - **OPT 1.4**: save as `input/images/cistec.openehr.medication_order.v1.opt`. Never put an OPT in `input/templates` or `input/archetypes`: the publisher would try to parse it as ADL and fail.
   - **Archetypes** (ADL 1.4): copy them into `input/archetypes/`.
2. Add `rm_release=1.1.0` to the first line of each ADL file if it is missing (`archetype (adl_version=1.4; rm_release=1.1.0; uid=...)`). IG Publisher 3.0.1 cannot load ADL 1.4 without it:

   ```bash
   sed -i '1s/^archetype (adl_version=1\.4; uid=/archetype (adl_version=1.4; rm_release=1.1.0; uid=/' input/archetypes/*.adl
   ```

3. Archetypes that crash the publisher's importer go into `input/images/` instead of `input/archetypes/`. Currently these are ACTION archetypes, and archetypes whose English description has no keywords. Record any such archetype on `input/pagecontent/known-issues.md`.
4. If node ids changed, update the FLAT examples in `input/includes/` and the narrative that quotes paths: `template.md`, `implementation.md` and `lifecycle.md` in `input/pagecontent/`.
5. Regenerate the mind map and commit the result:

   ```bash
   python scripts/FilesetToMarkmap.py --html
   ```

   This reads the web template and all ADL files under `input/`, and writes `input/images/template-mindmap.html` with its script `template-mindmap.js` (and the intermediate Markdown into `temp/`). The IG shows the page on the Mind map tab of the WebTemplate page. It has two views of the same nodes: the mind map, and an indented tree (`template-mindmap.html#tree`), switched with the buttons at the top right. Checkboxes there show or hide occurrences, data types, archetype ids and value-set links in both views. Coded elements link to their value set's section on `input/pagecontent/terminology.md`: a heading containing the node's id (e.g. *Route of administration* for `route`), else the first heading starting with the terminology's name (*EDQM*, *Local*, *openEHR*, *SNOMED CT*). It needs Python 3.9+ (standard library only) and Node.js: `npx` fetches `markmap-cli` on first use. Without `--html` it writes only the Markdown, e.g. for the markmap VS Code extension. See `python scripts/FilesetToMarkmap.py --help` for the options.

## Licence

The IG narrative is licensed under CC BY 4.0. The archetypes and the template keep their own licences (CC BY-SA 3.0 / 4.0), as stated in each file. The repository code is under the [Apache 2.0 licence](LICENSE).
