# Spec 01: Document schema

Status: v1 (`kb_schema: 1`). Source of truth for `kbtool.frontmatter` and `kbtool.schema`.

## Files

- A KB document is a UTF-8 Markdown file under `<root>/docs/**/*.md`.
- It begins with a frontmatter block delimited by lines containing exactly `---`.
- **Hard limit: 200 lines per document, frontmatter included** (`len(text.splitlines()) <= 200`).
  Longer topics are split into documents joined by `part-of` edges.

## Frontmatter format (strict YAML subset)

Only these constructs are accepted; anything else is a parse error.

| Construct | Example |
|---|---|
| scalar | `title: Terraform State` (quotes optional; `"` and `'` supported) |
| inline list | `tags: [state, backend]` |
| block list | `tags:` newline `  - state` |
| list of inline maps | `edges:` newline `  - {rel: requires, to: other-id}` |
| booleans / null / ints | `true`, `false`, `null`, `42` |
| comments | full-line `# ...`, or trailing ` # ...` on unquoted values |

Unsupported: anchors, multi-line scalars, nested block maps, duplicate keys.

## Fields

| Field | Req | Type | Rule |
|---|---|---|---|
| `id` | yes | str | `^[a-z0-9]+(-[a-z0-9]+)*$`, unique per layer, stable |
| `title` | yes | str | non-empty |
| `summary` | yes | str | non-empty, <= 200 chars; the text search and indexes show |
| `type` | yes | enum | `concept` `how-to` `reference` `decision` `runbook` |
| `domains` | yes | list[str] | >= 1; every entry exists in `domains.yml` |
| `status` | yes | enum | `draft` `stable` `deprecated` |
| `updated` | yes | str | ISO date `YYYY-MM-DD` |
| `tags` | no | list[str] | lowercase kebab-case |
| `edges` | no | list[map] | `{rel, to}`; see below |
| `sources` | no | list[str] | free text / URLs |
| `load` | no | enum | `on-demand` (default) or `always` (personal layer only) |
| `sensitivity` | no | enum | `shared` (default) or `private`; `private` is rejected in core |
| `overrides` | no | str | id of a core doc this personal doc intentionally replaces |

Unknown keys are errors (strict, so typos surface).

## Edges

`rel` is one of `requires`, `part-of`, `related`, `supersedes`, `see-also`.
Inverses are computed at index time, never hand-written:

| Declared | Inferred inverse |
|---|---|
| `requires` | `required-by` |
| `part-of` | `has-part` |
| `supersedes` | `superseded-by` |
| `related` | `related` |
| `see-also` | `see-also` |

Resolution: a core doc may target only core ids. A personal doc may target personal or core ids. Core never references personal.
`requires` edges must be acyclic.

## domains.yml

```yaml
domains:
  - {id: infrastructure, description: "IaC and platform"}
  - {id: terraform, description: "Terraform", parent: infrastructure}
```

`id` unique, kebab-case; `parent` (optional) must be another declared id. A personal KB may declare its own domains; a doc's domains resolve against its own layer's registry plus (for personal) core's.

## kb.yml (root marker)

```yaml
kb_schema: 1
layer: core        # or personal
name: my-kb
```

## Lint rules (codes)

Errors: `frontmatter`, `schema`, `line-limit`, `duplicate-id`, `unknown-domain`, `broken-edge`, `requires-cycle`, `secret`, `stale-index`, `private-in-core`, `load-always-in-core`, `override-missing`, `id-collision`.
Warnings: `orphan`, `pii`.
A line containing the token `kb-allow-secret` is exempt from secret/pii scanning.
