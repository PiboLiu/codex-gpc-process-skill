# Notion Upload

## Implementation

Notion upload is NOT implemented in this skill.
Use the **trendradar-notion-sync-skill** (private, `github.com/PiboLiu/trendradar-notion-sync-skill`)
to perform the actual upload. That skill provides the local Notion API helper
that supports file uploads and page attachment.

## Rule

Use the local Notion API path provided by trendradar-notion-sync-skill.

Do not use:
- Notion MCP
- browser automation

## Requirements

- `NOTION_TOKEN` must be present in the user environment
- the target page must already be shared with the integration

## Typical Upload Pattern

Upload generated images first:
- combined overlay plot (PNG, 150 DPI, for screen display)
- single-sample plots (PNG, 150 DPI)

Then append a Mn/Mw/PDI data table to the same page.

Upload raw `.arw` and PDFs only when the user explicitly asks for file attachments.
