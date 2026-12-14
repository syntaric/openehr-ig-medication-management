# WebTemplate rendering changes

This IG renders its openEHR WebTemplate with a patched IG Publisher. The patch changes the WebTemplate hierarchy table (`WebTemplateRenderer` in `org.hl7.fhir.services`), and a second patch changes the `openehr.base` package. Both are applied automatically, locally and in CI:

```bash
./_updatePublisher.sh   # download the pinned publisher release and compile the patched renderer into it
./_genonce.sh           # patch openehr.base, regenerate input/valuesets, build, fix RM links
```

| Piece | What it does |
| --- | --- |
| `patches/patch.env` | Pins the publisher release (`PUBLISHER_VERSION`) and the fork commits the patches come from (`RENDERER_SHA`, `BASE_SPEC_SHA`). |
| `patches/WebTemplateRenderer.java` | Byte-exact copy of the renderer at `RENDERER_SHA` on branch `webtemplate-name-nodeid-description` of `ehrfixian/org.hl7.fhir.core`. The build doesn't fetch anything from the fork. |
| `scripts/patch_publisher.sh` | Compiles that one class against `input-cache/publisher.jar` and replaces it inside the jar. No Maven build of the core is needed. Lombok isn't run: `@Slf4j` is replaced by the logger field it would generate. The stamp file `publisher.jar.patch` records what was applied. |
| `scripts/patch_openehr_base.py` | Installs `openehr.base` into the package cache if it's missing, and applies the [base-spec fix](#base-spec-patch). |
| `scripts/wt_valuesets.py` | Generates the [ValueSets for the input lists](#valuesets-for-input-lists). |
| `scripts/LinkTypesToBaseIG.py` | After the build: points RM type and RM attribute links to the openEHR base FHIR IG. |
| `.github/workflows/check-patches.yml` | Weekly drift check (`scripts/check_patches.py`). It opens an issue labelled `build-patches` when something needs attention. |

`PATCH_RENDERER=0 ./_updatePublisher.sh` builds with the stock renderer. If the patch fails, `PATCH_RENDERER=optional` (used for CI builds of `main`) falls back to the stock renderer with a warning.

**Only our build has these changes.** build.fhir.org and HL7's publication process run the stock publisher, so the patches show only on this IG's GitHub Pages site. The lasting fix is to get the changes upstream: see [Upstream status](#upstream-status).

### Updating a patch

- **New publisher release:** set `PUBLISHER_VERSION` in `patches/patch.env`, run `./_updatePublisher.sh` and then `./_genonce.sh`, and compare the WebTemplate page.
- **New renderer commit on the fork:** copy the file at the new commit, without changing it, and update `RENDERER_SHA`:

  ```bash
  . patches/patch.env   # after setting RENDERER_SHA
  curl -fsSL "https://raw.githubusercontent.com/$RENDERER_REPO/$RENDERER_SHA/$RENDERER_PATH" -o patches/WebTemplateRenderer.java
  ```

## Name column

- **Node ids:** names show as `Name [archetype_id/nodeId]`, for example `Case identifier [at0001]` or `Medication details [openEHR-EHR-CLUSTER.medication.v2]`. Nodes without a name fall back to their id.
- **AQL path pop-up:** hovering over a name shows its AQL path at once, in a pop-up whose text can be selected and copied. This replaces the native hover text, which some browsers were slow to show or didn't show. The pop-up is styled by `input/includes/fragment-css.html`. That file overrides the openEHR template's version of the same file, so if the template's version changes, its new content has to be copied in. Where that CSS isn't loaded, the pop-up stays hidden.
- **Icon colours:** each node's icon shows what kind of node it is. Archetype roots are light orange, RM attributes are dark blue and other archetype nodes are grey. Hovering over an icon names the kind. The colours are safe for colour-blind readers: they also differ in lightness, so they stay distinct with any colour vision deficiency and in greyscale. Green is not used, because people with red-green colour blindness confuse it with orange.
- **RM attributes:** nodes without a nodeId, such as `category`, `setting` and `current_state`, link to the RM class that declares them.
- **Width:** 41% of the table, down from about 52%. Long names wrap beside the tree, and a long `[archetype_id]` can break mid-identifier.
- **Tree lines:** the vertical lines run unbroken through rows that wrap onto more than one line.

## Description column

- This replaces the old Definition column. It shows the node description in the page language, falling back to the template's default language.
- For an RM attribute whose element has a terminology binding, it shows the ValueSet and the binding strength. The template's own term bindings are still added after the description.
- Width: 22%, up from about 14%.

## Type column

- Width: 11%. Generic types such as `DV_INTERVAL<DV_DURATION>` can break after the `<`.

## Inputs column

- **No type or attribute names:** the input type (`TEXT`, `CODED_TEXT`…) and the attribute name (`code`, `value`, `magnitude`, `unit`) are not shown, because the Type column already gives the data type.
- **Codes:** each code is on its own line, in code-phrase style:
  - openEHR codes look like `openehr::433 | event |`. Each is linked to its concept, under a heading such as "from Composition Category".
  - Local codes look like `at0143 | Ad-hoc mixture |`.
  - Codes from other terminologies look like `EDQM::20053000 | … |`.
  - A list with no terminology is treated as openEHR codes only when every code is found in the openEHR terminology.
- **ValueSet links:** each coded list starts with a "ValueSet: …" link. See [ValueSets for input lists](#valuesets-for-input-lists).
- **Long lists:** a list with a ValueSet link shows at most 7 codes, then "..." linking to the ValueSet. Hovering over it shows how many codes are left out. Lists without a ValueSet are shown in full.
- **Defaults:** shown as `Default: at0146 | Ingredient |`, or as the plain value for a non-coded default, for example `Default: 06:00:00.000`.
- **Validation:** ranges such as `>=1` start on a new line. Rules the table does not display, such as time formats, leave no blank line.
- Width: about 22%, up from about 15%.

## ValueSets for input lists

The WebTemplate model has no `contained` element, so the ValueSets for its input lists are separate IG resources. Run this before building whenever a template changes:

```bash
python3 scripts/wt_valuesets.py
```

It rewrites `input/valuesets/`, which the IG loads as a resource path, so do not edit those files by hand. For each coded input list:

- **Local at-codes of an archetype in `input/archetypes/`:** the IG Publisher already makes a CodeSystem and ValueSet for each coded node. If the template keeps the whole list, that ValueSet is used. If the template narrows it, a `.template` ValueSet is generated over the publisher's CodeSystem.
- **Local at-codes of any other archetype:** a CodeSystem (content `fragment`) and a ValueSet are generated, with the same URL pattern as the publisher's.
- **openEHR codes:** a ValueSet over the `openehr.base` CodeSystem that holds every code in the list.
- **EDQM, SNOMED CT and other external terminologies:** a ValueSet over the terminology's FHIR system.
- **Unit lists:** a ValueSet over UCUM.
- **Text suggestion and boolean lists:** no ValueSet.

The renderer can't search every ValueSet in the publisher. Instead it tries the ids the script uses, `{archetype}.{node}[.template|.units][-n]` under the IG canonical, and links one only if its codes and system match the list exactly.

**Known QA errors:**

- **Package units:** the dosage unit lists contain package units, such as `Anw`, `Blist` and `IE`, that are not valid UCUM. QA reports these as errors.
- **OIDs:** HL7 IGs require an OID on every ValueSet and CodeSystem, so QA reports one error per generated resource. The publisher's own archetype ValueSets get the same error.

## base-spec patch

The Description column depends on a fix to the `openehr.base` logical model, on branch `fix/webtemplate-localized-maps` of our fork `syntaric/base-spec`, proposed upstream as openehr-fhir/base-spec#8. It is the same change as ehrfixian's earlier `webtemplate-localized-maps` branch. It declares `localizedNames` and `localizedDescriptions` as maps keyed by language, so that they survive parsing.

`scripts/patch_openehr_base.py` applies it to the cached package (`~/.fhir/packages/openehr.base#<version in the IG's dependsOn>`) before each build. It adds `json-property-key = language` to both elements, in the differential and in the snapshot, and keeps the original as `StructureDefinition-WebTemplateItem.json.orig`. Running it again is safe. A refreshed package cache gets patched again on the next build, and once a package release has the fix, the script changes nothing. `--check` only reports.

## Upstream status

ehrfixian's pull requests hapifhir/org.hl7.fhir.core#2882 and openehr-fhir/base-spec#7 were closed by their author, without review. The renderer change is kept on the `ehrfixian` core fork branch, and copied into this repository as described above. We resubmitted the base-spec fix ourselves as openehr-fhir/base-spec#8, from `syntaric/base-spec`.

What should go where, so that the patches can be removed:

| Change | Target | Status |
| --- | --- | --- |
| `json-property-key` on `localizedNames` and `localizedDescriptions` | openehr-fhir/base-spec, then a new `openehr.base` release | PR openehr-fhir/base-spec#8 open (asks for a release too) |
| Node ids with names, descriptions, RM attribute and binding links, openEHR code links, code phrases, labelled defaults, list truncation, and the `DV_TEXT` → `DV-TEXT` lookup | hapifhir/org.hl7.fhir.core | To be resubmitted, as a smaller PR |
| Column widths, name wrapping, tree lines (post-processing of the table XHTML) | hapifhir/org.hl7.fhir.core, as features of `HierarchicalTableGenerator` | Needs discussion upstream |
| Icon colours (inline CSS filters) | core and the IG template, as CSS classes | Needs discussion upstream |
| AQL pop-up style (`.wt-name`, `.wt-aql`) | openehr-fhir/ig-template, `includes/fragment-css.html` | To be proposed. Then remove `input/includes/fragment-css.html` here |
| ValueSet links for input lists (an id convention shared with `scripts/wt_valuesets.py`) | The IG Publisher should generate the ValueSets itself | Needs discussion upstream. Stays here until then |
| Links to RM types and attributes in the base IG (`LinkTypesToBaseIG.py`) | This IG (link-target preference) | Stays here |
| Generic types such as `DV_INTERVAL<DV_DURATION>` aren't linked | hapifhir/org.hl7.fhir.core (resolve the generic's base type) | Not done yet |

## Renderer commits

| Commit | Change |
| --- | --- |
| `da354a2` | Show the nodeId with the name and add node descriptions |
| `4ce2f5a` | Link RM attributes and openEHR terminology codes |
| `870560b` | Drop input types and show codes as code phrases |
| `0ebe0f6` | Column widths, wrapping names and plainer inputs |
| `7c3ddda` | Labelled defaults and continuous tree lines |
| `f0247e3` | AQL path as a hover pop-up |
| `bc30291` | Colour node icons by kind |
| `03e368c` | Link input lists to their ValueSets |
| `e36f314` | Truncate long input lists and use colour-blind safe icon colours |
