# Notion Upload

## Rule

Use the local Notion API path.

Do not use:
- Notion MCP
- browser automation

## Requirements

- `NOTION_TOKEN` must be present in the user environment
- the target page must already be shared with the integration

## Existing Helper

Use a local Notion API upload helper that supports file uploads and page attachment.
Keep tokens outside the repo and load them from the environment.

## Typical Upload Pattern

Upload generated images first:
- combined overlay plot
- single-sample plots

Upload raw `.arw` and PDFs only when the user explicitly asks for file attachments.
