# Changelog

The first two numbers of each version identify the ScienceLogo language version
it supports. Server `0.3.x` works with language version `0.3`. The third
number counts the server's own releases for that language version.

## 0.3.0

### Added

- `declare_author` credits a workflow author by name, with optional ORCID,
  affiliation and contribution. It can append a credit or replace one by
  position, including when two authors share a name.
- `outline` lists authors in declaration order. Use `author:1`, `author:2`
  and so on to read or remove individual credits.
- The agent guide explains how ScienceLogo Documenter 0.3.0 presents credits
  on the website and in the PDF booklet, and how to declare performers separately.

### Changed

- The container now uses ScienceLogo 0.3 for validation, assessment, syntax
  conversion, the language reference and the default version of new libraries.
- Header edits keep credits before imports and includes. Moving or removing
  the first method item preserves the workflow credits and imports.
- Reading a single item in compact syntax now uses the reference translator
  even when the source is written in verbose syntax.

## 0.2.0

### Added

- An MCP server, over stdio, for writing and maintaining ScienceLogo
  workflows and libraries with language version 0.2.
- Every write is checked by the ScienceLogo reference reader before it is
  saved; a write the reader rejects leaves every file as it was.
- Reading and checking: `check` (reader, structural assessment and
  readability advice), `outline`, `read_workflow` in verbose or compact
  syntax, and `language_reference` for the manual, grammar, changelog and
  examples of the installed release.
- Writing: `create_workflow`, `create_library`, `write_fragment`,
  `remove_item`, `move_item`, and one tool for each construct: `set_workflow`,
  `declare_performer`, `declare_resource`, `declare_proposition`,
  `declare_interface`, `declare_procedure`, `add_stage`, `add_paired_stage`,
  `add_phase`, `add_requirement`, `add_mapping`, `import_library` and
  `add_include`.
- `describe_library` shows what a library provides, its procedures and
  record interfaces, before it is imported.
- `convert_syntax` rewrites a workflow or library in verbose or compact
  syntax with the reference translator, keeping comments.
- A guide for agents and the manual pages as MCP resources.
- A container image with Racket 9.3 and ScienceLogo 0.2, published to the
  GitHub Container Registry and the MCP Registry for each version tag.
