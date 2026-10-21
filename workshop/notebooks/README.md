# Native lab notebook deployment and safe defaults

**Local packaging/conversion verified; live notebook creation/execution pending.**
The Fabric Git connection targets `/fabric`, so these `/workshop/notebooks`
folders are not created by that Git sync alone. The organizer bootstrap packages
their native source strings and provisions the converted notebook definitions.
Resolve actual created names/IDs from a real successful run's organizer
`Files/r-compat/references.json`; do not assume item existence from these folders.

## Source-independent converter

`tools\hdaa_lab_assets.py` exposes:

```python
lab_documents(native_sources, binding)  # -> {display_name: ipynb_document}
```

The caller bundles the source strings at build/deployment time; the converter
does not open files, import workshop modules, execute notebook code, call Fabric
or grant permissions. Exact `native_sources` keys and source paths:

| Dict key / display name | Relative repository source |
|---|---|
| `HDAA Build Gold` | `workshop\notebooks\HDAA Build Gold.Notebook\notebook-content.py` |
| `HDAA Hack Starter` | `workshop\notebooks\HDAA Hack Starter.Notebook\notebook-content.py` |
| `HDAA Lab 1 Starter` | `workshop\notebooks\HDAA Lab 1 Starter.Notebook\notebook-content.py` |
| `HDAA Lab 1 Solution` | `workshop\notebooks\HDAA Lab 1 Solution.Notebook\notebook-content.py` |

Values are decoded native notebook strings, not paths or `.platform` JSON.
All four entries are required. `NATIVE_SOURCE_PATHS` exports this mapping;
`CONTRACT_VERSION` is `hdaa-native-lab-assets-v1`. Conversion preserves Markdown,
code, cell magics, metadata and parameter tags in nbformat 4.5 documents.
Code cells have empty outputs and null execution counts.

`binding` requires `workspace_id`, `lakehouse_id`, `lakehouse_name`,
`omop_schema`, `gold_schema`, `as_of`. IDs refer to the resolved organizer
workspace/shared foundation lakehouse. No tenant IDs are source defaults.
An optional `workspace_name` supplies the explicit **source-read** workspace name.

## Intentional binding policy

- **HDAA Hack Starter** is the only read-only fixture given the shared default
  lakehouse. Its source lakehouse and Gold schema defaults are filled. Without
  `workspace_name`, its source workspace name resolves from NotebookUtils
  `currentWorkspaceName` in that organizer workspace. Copying the fixture to
  another workspace requires reviewing source names and attachment.
- **Lab 1 Starter, Lab 1 Solution and Build Gold stay unbound.** Any existing
  lakehouse dependency is removed. Source OMOP/Gold schema and as-of defaults,
  and the shared **source_lakehouse** name, are filled where those original
  parameter defaults exist. Without optional `workspace_name`,
  `source_workspace` intentionally stays blank for access-card setup.
- Participants save a copy, select their own separate writable schema-enabled
  lakehouse, and set the shared source workspace name before running.
  `local_schema`, `output_table`, `target_schema` and
  `publication_manifest_path` are never auto-bound or changed. The Build Gold
  notebook additionally requires a reviewed target schema and publisher manifest.
- Only known blank environment defaults and the original default analytical
  date are replaced, in tagged parameter cells. Custom nondefault values and
  unrelated code are preserved. No writable output is redirected to shared data.
- A conservative write-regression check protects the known read-only fixture.
  It is not a sandbox for arbitrary untrusted source; use the trusted versioned
  repository bundle and actual read-only permissions.

## Fresh-session self-containment

`workshop\build_assets.py` embeds the canonical `tools\hdaa_gold.py` source
directly into each native notebook's initialization cell. That cell loads the
helper into an in-memory module. No helper files, notebook resource uploads,
developer checkout, scratch-code directory or preceding notebook session are
required. Fabric provides Spark and NotebookUtils; helper imports otherwise use
the standard library. An unbound writable notebook still deliberately stops
until the participant selects the correct lakehouse.

`metadata.hdaa_lab_assets` records converter version, native-source checksum,
embedded-helper checksum, binding policy, setup guidance and
`resources_required=[]`. The converter rejects stale notebooks without the
embedded helper and mixed-helper-version bundles. Existing Git resource copies
are retained for compatibility but are not required by converted documents.

Regenerate native sources after changing the canonical helper:

```powershell
python -B workshop\build_assets.py
python -B -m unittest discover -s tools -p test_hdaa_lab_assets.py -v
```

Local conversion/fresh-namespace tests do not establish live Fabric import,
Spark execution, participant permissions or browser recovery acceptance.
