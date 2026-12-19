---
name: LipiParse
description: A checked-document workspace: the original beside the extracted data, every row proven or flagged.
colors:
  accent: "oklch(0.38 0.09 155)"
  accent-hover: "oklch(0.31 0.09 155)"
  paper-bg: "oklch(0.945 0.024 155)"
  sheet: "oklch(0.985 0.02 155)"
  sheet-recess: "oklch(0.955 0.022 155)"
  ink: "oklch(0.22 0.03 155)"
  ink-secondary: "oklch(0.42 0.03 155)"
  ink-muted: "oklch(0.48 0.025 155)"
  rule: "oklch(0.9 0.024 155)"
  rule-strong: "oklch(0.72 0.05 155)"
  row-selected: "oklch(0.91 0.035 155)"
  tick-ok: "oklch(0.52 0.12 155)"
  flag-fail: "oklch(0.5 0.19 27)"
  caution: "oklch(0.45 0.1 75)"
typography:
  display:
    fontFamily: "Anek Latin, Anek Gujarati, Anek Devanagari, system-ui, sans-serif"
    fontSize: "clamp(2.25rem, 5vw, 3.5rem)"
    fontWeight: 500
    lineHeight: 1.08
    letterSpacing: "-0.02em"
  headline:
    fontFamily: "Anek Latin, Anek Gujarati, Anek Devanagari, system-ui, sans-serif"
    fontSize: "1.5rem"
    fontWeight: 500
    lineHeight: 1.25
    letterSpacing: "-0.01em"
  title:
    fontFamily: "Anek Latin, Anek Gujarati, Anek Devanagari, system-ui, sans-serif"
    fontSize: "1.125rem"
    fontWeight: 500
    lineHeight: 1.55
  body:
    fontFamily: "Anek Latin, Anek Gujarati, Anek Devanagari, system-ui, sans-serif"
    fontSize: "0.9375rem"
    fontWeight: 400
    lineHeight: 1.55
    fontFeature: "tnum"
  label:
    fontFamily: "Anek Latin, Anek Gujarati, Anek Devanagari, system-ui, sans-serif"
    fontSize: "0.8125rem"
    fontWeight: 500
    lineHeight: 1.5
rounded:
  control: "2px"
  ring: "8px"
  pill: "999px"
spacing:
  xs: "4px"
  sm: "8px"
  md: "16px"
  lg: "24px"
  xl: "32px"
  xxl: "64px"
components:
  button-primary:
    backgroundColor: "{colors.accent}"
    textColor: "#ffffff"
    rounded: "{rounded.control}"
    padding: "0 16px"
    height: "40px"
  button-primary-hover:
    backgroundColor: "{colors.accent-hover}"
  button-secondary:
    backgroundColor: "{colors.sheet}"
    textColor: "{colors.ink}"
    rounded: "{rounded.control}"
    padding: "0 16px"
    height: "40px"
  field:
    backgroundColor: "{colors.sheet}"
    textColor: "{colors.ink}"
    rounded: "{rounded.control}"
    padding: "0 12px"
    height: "40px"
  pane:
    backgroundColor: "{colors.sheet}"
    textColor: "{colors.ink}"
    rounded: "{rounded.control}"
    padding: "24px"
  nav-item:
    textColor: "{colors.ink-secondary}"
    rounded: "{rounded.control}"
    padding: "0 12px"
    height: "36px"
  nav-item-active:
    backgroundColor: "{colors.sheet-recess}"
    textColor: "{colors.ink}"
---

# Design System: LipiParse

## Overview

**Creative North Star: "The Working Paper"**

LipiParse looks like the sheet a chartered accountant already trusts: ruled columns, a margin for marks, a pencil tick beside every line that agrees and a ring round the one that does not. It is a place to check numbers, not to be sold to. The page is quiet so the data is loud, and the single moment of colour on any screen is the mark that says a row is proven or flagged.

The system is built for month-end work on a laptop and for a first-time user on a phone. Density is high in the grid and generous elsewhere. Gujarati, Devanagari and Latin share one family (Anek) so a narration in any script sits on the same baseline and weight as the figures beside it.

The same structure carries four colour themes (green pad, blue ledger, buff pad, plum register) and a light and dark mode. Colour is data: a theme is a hue and a chroma, and every neutral, rule and ink is derived from them.

**Key Characteristics:**
- Ruled and columnar: vertical rules between data columns, a double rule under the page header, no cards-in-cards.
- Marks, not badges: status is a drawn tick or a ringed cross, never colour alone.
- One original beside one extraction, always side by side on wide screens.
- Tabular figures everywhere; Indian digit grouping (2,13,530.00).
- Three scripts, one family, one baseline.

## Colors

Restrained: tinted neutrals from a single hue, one deep accent for the primary action, and two semantic marks (ok, fail) that appear only on checks.

### Primary
- **Pad Green** (oklch(0.38 0.09 155)): the primary action, the active switch, the focus ring family. It follows the active colour theme's hue; in dark mode it becomes a light tint (oklch(0.86 0.1 hue)) with dark text.

### Neutral
- **Paper Ground** (oklch(0.945 0.024 155)): page background around the sheets.
- **Sheet** (oklch(0.985 0.02 155)): panes, header, sidebar, fields.
- **Sheet Recess** (oklch(0.955 0.022 155)): hover and active nav, switch tracks, the halo around the original document.
- **Ink** (oklch(0.22 0.03 155)), **Ink Secondary** (oklch(0.42 0.03 155)), **Ink Muted** (oklch(0.48 0.025 155)): three text roles only; Ink Muted still passes 4.5:1 on Sheet.
- **Rule** (oklch(0.9 0.024 155)) for column and row lines; **Rule Strong** (oklch(0.72 0.05 155)) for pane borders, header underline and field borders.
- **Row Selected** (oklch(0.91 0.035 155)): the selected grid row and its matching line in the original.

### Semantic
- **Tick Ok** (oklch(0.52 0.12 155)) and **Flag Fail** (oklch(0.5 0.19 27)): used only on check marks, failed-cell rings and the failed-row tint (7% alpha). Dark mode lifts both to lightness 0.76 to 0.78.
- **Caution** (oklch(0.45 0.1 75)): unsaved changes.

### Themes and modes
Themes swap `--hue` and `--c` only: green 155 / 0.02 (default), blue 258 / 0.02, buff 85 / 0.035, plum 335 / 0.02. Dark mode re-derives every neutral at lightness 0.19 to 0.27 and inks at 0.67 to 0.94. The original-document artifact stays light in both modes because it represents a real page.

**The Marks Over Colour Rule.** A check is never communicated by colour alone: ok is a drawn tick, fail is a cross inside a ring, and the failing cell carries its own ring. Remove the colour and the state must still read.

**The One Flag Rule.** On any screen the only saturated colour is the flag on a failing row. Accent is for the action; everything else is a tinted neutral.

## Typography

**Display, body and label font:** Anek Latin, Anek Gujarati, Anek Devanagari (with system-ui, sans-serif). The browser picks the script file per glyph; set `lang` on narrations so Indic shaping is right.

**Character:** neutral, slightly wide, built for tables. Indic and Latin letters share x-height and stroke weight, so mixed-script cells do not look patched.

### Hierarchy
- **Display** (500, clamp(2.25rem, 5vw, 3.5rem), 1.08, -0.02em): landing headline only. Balanced wrapping.
- **Headline** (500, 1.5rem, 1.25): section titles on public pages.
- **Title** (500, 1.125rem to 1.75rem): page titles in the workspace (1.75rem), lead paragraphs (1.125rem).
- **Body** (400, 0.9375rem, 1.55): tabular figures on (`font-variant-numeric: tabular-nums`). Measure 52 to 62ch for prose.
- **Label** (500, 0.8125rem, 1.5): column headers, field labels, meta. Sentence case; never uppercase with tracking.

**The Tabular Rule.** Every number sits in a right-aligned column with tabular figures and Indian grouping, two decimals for money. Mixing formats in one screen is a defect.

## Layout

A shell of header, optional 240px sidebar (workspace views only) and a main column capped at 1480px with 32px padding (16px under 1100px). Panes sit on a 16px gap; page sections are separated by 64px. The job view is a three-pane grid: original (4fr) beside data (7fr), with checks and revisions below the data. Editor mode hides the original and puts checks in a 340px right column. Everything is on a 4px scale: 4, 8, 12, 16, 20, 24, 32, 40, 64.

Under 1100px every grid collapses to one column in reading order (data, checks, original); the sidebar becomes a horizontal strip; the public nav is hidden. Tables scroll horizontally inside their pane rather than shrinking text below 12px.

## Elevation & Depth

Flat. There are no drop shadows. Depth is a 1px strong rule around each pane, a double rule under the header, and a 4px halo (`box-shadow: 0 0 0 4px` in Sheet Recess) around the original document so it reads as a loose page laid on the desk. In dark mode the same rules apply with lighter rules on darker sheets.

**The Flat Sheet Rule.** Surfaces never float. Overlays that must (the toast) use solid Ink on Paper with no blur.

## Shapes

Square and ruled. Controls and panes use a 2px radius (so they feel cut, not pillowed). Pills (999px) are reserved for revision labels and the switch. The one soft shape is the 8px ring drawn round a failing cell, which is meant to look like a pencil circle. Marks are 20px: a tick (no container) for ok, a cross in a 1.5px circle for fail.

## Components

### Buttons
- **Shape:** 2px radius, 40px high (48px for large), 16px horizontal padding, 500 weight.
- **Primary:** Pad Green fill, white text, same-colour border. Hover darkens to Accent Hover. One per view.
- **Secondary:** Sheet fill, Ink 1px border, Ink text. Hover fills with Sheet Recess.
- **Quiet:** transparent, Rule Strong border, used beside a primary.
- **Press:** 1px downward translate. **Focus:** 2px outline in the focus colour, 2px offset.

### Fields and search
- **Style:** Sheet fill, 1px Rule Strong border, 2px radius, 40px high. Search shows its icon inside and takes the focus ring on the wrapper.
- **Switch:** 40x24 pill, accent when on. Used for keep-history.

### Panes
- 24px padding (16px for the original), 1px Rule Strong border, Sheet fill, no shadow. A title row with a Title on the left and a muted note on the right.

### The data grid
- Header row 13px label with a 2px Rule Strong underline. Rows 1px Rule, vertical 1px Rule between columns. Mark column first, then row number, date, narration, then three right-aligned numeric columns.
- Selected row: Row Selected tint. Failed row: 7% fail tint plus a ringed balance cell. Changed cell (after an edit): ok tint on that cell until the next save.
- Cells are directly editable; Enter commits, an invalid number reverts with a message.

### Original document
- A light page with a document title in the source script, meta line, and a ruled table. The matching line is highlighted when a grid row is selected. Always read-only.

### Check list
- Failing checks first, each with a mark, a plain statement ("Row 7: balance does not match") and the numbers behind it. Selecting one selects the row. Passing summary last.

### Navigation
- Public: brand, four text links, colour swatches (24px circles, the selected one ringed), Light/Dark segmented control, a quiet Sign in link and one primary button. Workspace: 240px sidebar with 36px rows, 16px icons, active row on Sheet Recess.

### Motion
See "Motion" below; it is part of the component behaviour, not decoration.

## Motion

Motion in LipiParse explains a change of state. It is added where a user would otherwise miss that something happened, and nowhere else. The page is still when the user is reading or typing.

**Tokens.** Easing: `cubic-bezier(0.22, 1, 0.36, 1)` (exponential ease-out) for everything. Durations: 120ms feedback (hover, press, selection), 160ms entering or leaving (toast, pills, menus), 240ms guided movement (scrolling the original to a line), 400ms at most for a confirmation settle. Properties: `color`, `background-color`, `border-color`, `opacity`, `transform`, and `box-shadow` for rings. Never width, height, margin, top or left.

**Where motion is required**
1. **A check clearing.** When an edit turns a failing row into a passing one: the cross cross-fades to a tick (160ms), the row tint fades out (240ms), the ring round the cell retracts, and the status line ("1 row needs review") changes to "All rows pass. Ready to export" with a 160ms fade and 4px rise. This is the product's proof moment and must never be instant.
2. **A check failing.** The reverse, but the ring appears with a single 160ms fade, no shake or pulse.
3. **Row selection.** Tint changes in 120ms. The original pane scrolls the matching line into view over 240ms (`scrollIntoView({ behavior: 'smooth', block: 'center' })`) and the line's highlight fades in.
4. **Committing a cell edit.** The cell takes the changed tint with a 400ms settle; the "Unsaved changes" pill fades in with a 4px rise (160ms).
5. **Saving a revision.** The new revision slides into the top of the list (160ms fade and 8px rise); the toast rises 16px and fades in (160ms), holds 2.8s, fades out.
6. **Uploading and running.** Drag-over changes the drop zone border and text colour in 120ms. A running job shows a determinate bar when progress is known, otherwise one 2px hairline that sweeps once per second **only while the job is actually running**. Queued jobs show text, not motion.
7. **View changes.** Moving between routes fades the main column in (120ms) with an 8px rise. No per-element stagger.
8. **Theme and mode.** Switching colour theme or light/dark crossfades surfaces over 160ms using colour transitions (or the View Transitions API where supported). Never a flash.
9. **Switches, buttons, nav items.** Colour and background transitions of 120ms; press is a 1px translate.
10. **The landing demo.** One authored moment: on first view, after 600ms, the sample row 7 corrects itself (the balance changes to 2,13,530.00, the check clears per rule 1). A Replay link repeats it. This is the only scripted animation on the public pages.

**Where motion is not wanted.** Section reveals on scroll, parallax, floating or breathing elements, looping decoration, bouncy springs, hover scaling of panes, animated number counters on static facts, skeleton shimmer on content that loads in under a second.

**Reduced motion.** With `prefers-reduced-motion: reduce` all transitions and smooth scrolling are off. State still changes immediately and every change is carried by the mark and the text, so nothing depends on seeing the animation. The landing demo shows its end state with Replay as an instant swap.

**The Explain-A-Change Rule.** If removing an animation would not make a user wonder what just happened, remove it.

**The Honest Loop Rule.** Nothing loops unless the thing it represents is genuinely in progress right now.

## Do's and Don'ts

### Do:
- **Do** keep the original and the data side by side whenever the screen is 1100px or wider.
- **Do** carry every status in a drawn mark plus text; use colour as reinforcement only.
- **Do** set `lang="gu"` or `lang="hi"` on Gujarati and Hindi text.
- **Do** right-align figures with tabular numerals and Indian grouping, two decimals for money.
- **Do** derive new colour themes from `--hue` and `--c`; add a theme by adding one block.
- **Do** keep demo data labelled as sample data until real documents are used.
- **Do** write errors as the problem plus the recovery ("Enter a number, for example 2,13,530.00").

### Don't:
- **Don't** use gradients, glows, blur, drop shadows, gradient text or emoji. The system is flat and ruled.
- **Don't** use a side-stripe accent border on cards or rows, or nest cards inside cards.
- **Don't** invent customer counts, ratings, prices or compliance claims; none are confirmed.
- **Don't** put a coloured fill on a failing row that competes with the ring and mark; the tint stays at 7% alpha.
- **Don't** animate layout properties, loop decoration, or stagger entrances.
- **Don't** shrink table text below 12px on small screens; scroll the table instead.
