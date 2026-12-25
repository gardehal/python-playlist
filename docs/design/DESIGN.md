---
name: Python Playlists
description: Dark, low-glare media interface. Muted silver text on near-black, with evergreen surfaces and gold accents.
colors:
  background: "#070D0B"
  text: "#B5B5B5"
  text-hover: "#EBEBEB"
  primary: "#013D33"
  primary-light: "#025A4D"
  secondary: "#02866F"
  accent: "#D4AF37"
  debug: "#FF8C00"
typography:
  body:
    fontFamily: 'system-ui, -apple-system, "Segoe UI", Roboto, "Helvetica Neue", "Noto Sans", "Liberation Sans", Arial, sans-serif'
    fontSize: "1rem"
    fontWeight: "400"
    lineHeight: "1.5"
spacing:
  spacing-sm: "0.35rem"
  spacing-md: "0.75rem"
  spacing-lg: "1rem"
  border-thin: "1px"
  border-thick: "4px"
rounded:
  md: "0.375rem"
components:
  button:
    backgroundColor: "{colors.primary}"
    textColor: "{colors.text}"
    rounded: "{rounded.md}"
  button-hover:
    backgroundColor: "{colors.primary}"
    textColor: "{colors.text-hover}"
  input:
    backgroundColor: "{colors.primary-light}"
    textColor: "{colors.text}"
    rounded: "{rounded.md}"
  link:
    textColor: "{colors.accent}"
  link-hover:
    textColor: "{colors.text-hover}"
---

# Overview
A dark media browser for playlists and queued streams. The interface is meant to sit quietly in the background: low-glare silver text on near-black, evergreen surfaces for controls, and gold reserved for links and the one or two elements that need attention. Layout is a centred column with a dense grid of stream tiles. The app is dark only, with no theme switch. It is a single-user tool, so it favours plain text, tables and buttons over decoration. There is no icon library: the only icons are emoji. A base component library supplies the grid, forms, modals and toasts, and the project overrides its colours.

# Colors
- background: Page background. Near-black with a green tint.
- text: Default body and label text. Muted silver so the page stays low-glare.
- text-hover: Text on hover and on active controls. Brighter than `text`.
- primary: Button fill and the base for surfaces that hold controls.
- primary-light: Input background, one step lighter than `primary`.
- secondary: Input borders and secondary separators.
- accent: Links, button borders, checkboxes and radio buttons. Use gold sparingly.
- debug: Dark orange border of the debug tools container only. It is the one colour outside the gold palette, so debug actions stand out from normal controls.

# Typography
One family for everything: the system font stack in the front matter. Body text is 1rem at weight 400 with a line height of 1.5. Do not introduce a display or heading face.

# Layout & Spacing
- The main content column is 70% of the viewport width and centred.
- Stream tile grids use four columns with a minimum column width of 15rem and a gap of `spacing-lg`.
- Vertical rhythm inside tiles uses `spacing-sm`. Padding below scrollable lists uses `spacing-md`.
- Buttons use a `border-thick` (4px) solid `accent` border. Inputs use a `border-thin` (1px) solid `secondary` border.
- The page header holds the site title and a horizontal navigation row. Add a navigation link only through the shared layout, not per page.
- Related buttons sit in a row. The gap between them comes from the markup, with no custom spacing rule. Modals and forms use the base library's default inner spacing.
- Debug tools, when enabled, sit in a `debug-tools` container at the top of any action or control area, above the main action row.
- Toast messages are fixed to the top right of the viewport.

## Page patterns
Use these patterns for new pages. Copy an existing page with the same pattern and do not invent a new structure.
- List page: one page title, a row of create buttons, then either a list of links or a table. Show "No items" text when the list is empty.
- Detail page: one page title with the name, label and value rows, action rows, then a child list section with its own heading and rule, then modals.
- Play page: navigation row, add-to-other-playlist row, the media area, then the "next items" grid.
- Create and edit page: one page title, the rendered form, then an optional error message below the form. Every create and edit action uses this pattern.
- Deletes and special dialogs are not pages. Use the Modal component instead, for example delete confirmation and download as mp3.
- Every page has exactly one `h1`. Section headings below it use `h2` or `h4`.

# Elevation & Depth
Flat. No shadows. Separation comes from background colour steps, not from elevation.

# Shapes
Corners use `rounded.md` on buttons and inputs. Stream tile thumbnails are square-cornered.

# Motion
None defined. Do not add transitions or animations unless the user asks for them.

# Components

## Button
Filled with `primary`, text in `text`, 4px `accent` border, `md` corners.
- States: default (`button`), hover (`button-hover`, text brightens to `text-hover`), disabled (the base library's disabled style).
- Every contextual button variant in the base library (primary, secondary, danger, success and so on) renders as this default button. Use the default for all actions.
- Navigation uses an `<a>` styled as a button. Use a `<button>` only when the action runs JavaScript or submits a form.
- Order on a detail page: navigation first, then data actions, then export and bulk actions, then edit, then delete last.
- A button that should not stretch uses a content-sized variant (`width: fit-content`).
- A disabled navigation button shows as disabled, for example when there is no default playlist.

## Debug Tools
A container with a 4px `debug` (dark orange) border and `spacing-md` padding. It holds a "Debug tools" label and a row of debug buttons, and is shown only when `DEBUG_TOOLS` is on.
- Place it at the top of an action or control area, above the main action row.
- Its buttons use the default Button component. Only the container border is orange.

## Icon Toggle
An emoji control in a table cell: 👁️ for unwatched, 🙈 for watched. It updates in place with a request, with no page reload.
- States: unwatched (👁️), watched (🙈).
- Do not style an icon toggle as a button. Give it its own look.

## Input
Filled with `primary-light`, text in `text`, 1px `secondary` border, `md` corners. Applies to text, password, email, number, textarea and select fields.
- States: default, focus (the base library's focus ring), disabled (the base library's disabled style).
- Do not add inline styles to inputs. Set them through the shared rules.

## Checkbox
Checked state filled with `accent`, with the accent used for the checkbox border and tick. Radio buttons take the same accent.
- States: unchecked, checked, focus (the base library's focus ring).

## Table
A plain table with header cells, no styling beyond the browser defaults and the palette. Column order is usually index, name or details, then the detail columns, then actions.
- States: None defined.
- If the list is empty, show text, not an empty table.
- Modal lists use the base library's hover table style. No other table variant exists.

## Modal
A centred dialog. Its content uses the background colour with a thin `accent` outline, and its header and footer separators use `primary-light`. Reuse the style of the existing audio dialog for new dialogs that should match it.
- Used for: delete confirmation, which names the item being deleted, and special dialogs such as download as mp3. Opening a modal does not navigate.
- Header: the title on the left and a close (×) button at the top right. The close button discards changes, like cancel.
- Footer: secondary actions first (for example reset), then save, then cancel last on the right. Save and cancel are both default buttons, so the order carries the meaning, not the style.
- States: open, closed.

## Toast
A flash message fixed to the top right. It hides itself after a few seconds.
- States: one per category: `success`, `info`, `warning`, `error`. The `error` category is not mapped to a colour yet (see Do's and Don'ts).
- Use toasts for success and error messages. Do not use browser alerts in new code.

## Video Player
A full-width container with a 16:9 player, used for embedded and native video on the play page.
- States: None defined.

## Queue Stream Tile
A card in the next-queue grid: a 16:9 thumbnail cropped to fill its frame, then a title line in `text`.
- Long titles wrap onto a maximum of two lines and are clamped after that. Long source names wrap anywhere.
- States: None defined beyond the link states below.

## Links
Gold (`accent`) text, with no underline by default. Hover changes to `text-hover`. Links fit their content width.
- States: default (`accent`), hover (`text-hover`).
- Use a plain link for a navigation target that is not an action. External links open in a new tab.

# Accessibility & Interaction
- Text on `background` is about 9.6:1. Text on `primary` is about 6.0:1. Accent on `background` is about 9.3:1. All meet WCAG AA for normal text.
- Do not use `accent` for body text on `primary`-coloured surfaces without checking contrast.
- Hover and focus must be visible. Keep the base library's focus ring unless it is replaced by an equally visible style.

# Do's and Don'ts
- Do use `accent` for links and the main call-to-action border. Keep it rare.
- Do keep the 70% content column. Changing the width is a layout change, so confirm it first.
- Don't add new colours. Map any new need onto the existing palette first. The one exception is `debug`, reserved for the debug tools container.
- Don't add shadows, gradients or motion without an explicit request.
- Don't introduce a red error colour silently. The toast error category has no colour mapping yet; decide that as a design change.
- Do write status messages as toasts. Don't add inline colour styles to a message.
- Don't add an icon set. Use emoji only, matching the existing toggle.
- Don't put a delete or a special dialog on its own page. Use a modal.
- Don't copy the known drift below into new work.

## Known drift (do not copy)
These are inconsistencies in the current code. They are listed so new work avoids them, and each one should be fixed as a design decision.
- The icon toggle is styled as a button inside a table cell. New icon toggles should not look like buttons.
- Destructive actions have the same colours as the default button, so they do not look different yet.
- The add-to-playlist modal uses the default modal style rather than the audio-dialog style. Its background may not match the page. Unverified in a browser.
- The toast colour map has no entry for the `error` category, so error toasts show in the default primary colour.
- Some pages still use browser alerts for JavaScript errors. New code uses toasts.
- Some pages use lists for navigation and others use tables. Use a table when rows have more than one column.
- Several actions link to placeholders marked "Not Implemented". Do not treat them as a pattern.
- Some elements have inline style attributes in the layout and modal templates. Do not add more; put new rules in the project's shared style source.
- The modal outline width is not a token, so it sits outside the spacing tokens.
