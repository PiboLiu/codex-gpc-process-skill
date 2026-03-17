# PDF Report Parsing

## Scope

This skill keeps only:
- `Mn`
- `Mw`
- derived `PDI = Mw / Mn`

Ignore:
- `Mz`
- `Mz+1`
- `Mv`
- other report fields

## Single-Peak Reports

For single-peak reports:
- read the first-page summary block after the `多分散性` header
- use the first value as `Mn`
- use the second value as `Mw`

## Multi-Peak Reports

For multi-peak reports:

1. Scan all pages for repeated markers like `Mp: 37894 名称: 2`.
2. Deduplicate distributions in first-seen order.
3. Read the first-page summary block after `多分散性`.
4. Reconstruct `Mn` and `Mw` by distribution count:
   - first `N` values are `Mn`
   - next `N` values are `Mw`
5. Map those values to the deduplicated distribution order.

Do not collapse the PDF to the first visible row.

## Known Validated Examples

### `186MA6.pdf`

Observed markers:
- `Mp: 37894 名称: 2`
- `Mp: 18934 名称: 1`

Implication:
- two distributions must be preserved

### `20260304.pdf`

Observed markers:
- `Mp: 219528 名称: 1`
- `Mp: 7961 名称: 2`

Implication:
- two distributions must be preserved

## Escalation Rule

If the number of summary values is insufficient for the detected distribution count, stop and report the PDF as ambiguous instead of silently reducing it to one peak.
