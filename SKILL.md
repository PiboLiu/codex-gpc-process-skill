---
name: codex-gpc-process-skill
description: Use when processing GPC batches from .arw files with same-stem PDF reports, especially for plotting chromatograms, extracting Mn and Mw from single- or multi-peak reports, building batch summaries, or publishing generated GPC plots to Notion through the local Notion API path.
---

# Codex GPC Process Skill

## Overview

Use this skill for folder-based GPC work where raw data is stored as `.arw` and molecular-weight reports are stored as same-stem `.pdf`.

Output scope:
- inspect and count `.arw` files
- generate one normalized plot per sample
- generate one combined overlay plot
- extract only `Mn` and `Mw`
- derive `PDI = Mw / Mn`
- write a batch summary text file
- optionally upload generated images to Notion through the local Notion API workflow

Do not treat a previous batch's x-range as a global default. Infer the window from the current batch unless the user gives explicit limits.

## Workflow

### 1. Inspect the folder

- Confirm the target folder exists.
- Count `.arw` files.
- Check whether same-stem `.pdf` files are present.
- Read one `.arw` header to confirm it becomes two-column numeric data after metadata lines.

### 2. Determine the x-window

- If the user gives `x-min/x-max`, use them.
- Otherwise infer a shared window from the main peak positions across the current batch.
- Record the final x-window in the summary file and final response.

### 3. Extract molecular-weight metrics

- Read the full PDF, not only the first visible row.
- Keep only `Mn` and `Mw`.
- Derive `PDI = Mw / Mn`.
- If the PDF is multi-peak, preserve every detected distribution in the summary.
- Do not include `Mz`, `Mz+1`, `Mv`, or other fields in the final result.

See `references/pdf-report-parsing.md` when a PDF has multiple distributions.

### 4. Generate plots

- Single-peak legend:
  - `<sample> | Mn=<...> Mw=<...> PDI=<...>`
- Multi-peak legend with up to two distributions:
  - `<sample> | D1 Mn=<...> Mw=<...> PDI=<...> | D2 Mn=<...> Mw=<...> PDI=<...>`
- If more than two distributions make the legend unreadable, abbreviate the legend and keep full details in the summary.

### 5. Write summary

Each summary row must include:
- sample name
- distribution label if multi-peak, for example `D1`
- Mn
- Mw
- PDI
- plot filename
- PDF status

Also include:
- combined plot filename
- x-range used

### 6. Publish to Notion when requested

Notion upload is handled by the **notion-page-database-ops-skill** (private skill).
When a Notion page ID is provided, delegate the upload step to that skill.

Preferred path:
- local Notion API only (via notion-page-database-ops-skill)

Do not use:
- Notion MCP
- browser automation

Auth:
- `NOTION_TOKEN` must exist in the user environment

Upload policy:
- upload generated image files by default (combined overlay first, then per-sample)
- upload raw `.arw` or PDFs only if the user explicitly asks for file attachments
- append a Mn/Mw/PDI data table to the same Notion page

## Scripts

### `scripts/process_gpc_batch.py`

Batch workflow for one folder:

```bash
python scripts/process_gpc_batch.py /path/to/gpc-folder
```

Explicit window:

```bash
python scripts/process_gpc_batch.py /path/to/gpc-folder --x-min 20 --x-max 32
```

### `scripts/plot_gpc_curve.py`

Direct plotter for one or more `.arw` files:

```bash
python scripts/plot_gpc_curve.py --x-min 8 --x-max 36 sample1.arw sample2.arw
```

## Verification

Before claiming completion, verify:
- expected number of `.arw` files were processed
- each required single plot exists
- combined plot exists
- summary file exists
- if Notion upload was requested, the upload response reports success

## Failure Handling

If `.pdf` is missing:
- still generate the plot
- mark `Mn`, `Mw`, and `PDI` as unavailable
- report the missing PDF explicitly

If the PDF is multi-peak:
- never collapse to the first extracted row
- keep every distribution in the summary

If Notion auth is missing:
- stop before upload
- ask for `NOTION_TOKEN`

If saving to a Unicode path fails:
- run from inside the target folder and save outputs with relative filenames

## References

- `references/pdf-report-parsing.md`
- `references/notion-upload.md`
