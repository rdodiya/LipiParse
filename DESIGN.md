---
name: LipiParse
description: A checked-document workspace: the original beside the extracted data, every row proven or flagged.
colors:
  # Light. Dark values are in "Light and dark" below. Token names follow shadcn/ui.
  background: "#f5f8f8"
  foreground: "#0e1c1f"
  card: "#ffffff"
  primary: "#0b6862"
  primary-foreground: "#ffffff"
  secondary: "#e8f1f1"
  muted: "#eef3f3"
  muted-foreground: "#4f6165"
  accent: "#e1efee"
  border: "#dbe4e5"
  input: "#84969a"
  ring: "#0b7f78"
  destructive: "#b42318"
  success: "#11744a"
  caution: "#8a5100"
  highlight: "#d3ebe8"
  changed: "#ddf3e6"
  paper: "#fffefa"
  paper-ink: "#1f2321"
typography:
  display:
    fontFamily: "Inter, Noto Sans Gujarati, Noto Sans Devanagari, system-ui, sans-serif"
    fontSize: "clamp(2.25rem, 5vw, 3.5rem)"
    fontWeight: 600
    lineHeight: 1.08
    letterSpacing: "-0.02em"
  headline:
    fontFamily: "Inter, Noto Sans Gujarati, Noto Sans Devanagari, system-ui, sans-serif"
    fontSize: "1.5rem"
    fontWeight: 600
    lineHeight: 1.25
    letterSpacing: "-0.01em"
  title:
    fontFamily: "Inter, Noto Sans Gujarati, Noto Sans Devanagari, system-ui, sans-serif"
    fontSize: "1rem"
    fontWeight: 600
    lineHeight: 1.4
  body:
    fontFamily: "Inter, Noto Sans Gujarati, Noto Sans Devanagari, system-ui, sans-serif"
    fontSize: "0.9375rem"
    fontWeight: 400
    lineHeight: 1.55
    fontFeature: "tnum"
  label:
    fontFamily: "Inter, Noto Sans Gujarati, Noto Sans Devanagari, system-ui, sans-serif"
    fontSize: "0.8125rem"
    fontWeight: 500
    lineHeight: 1.5
rounded:
  control: "8px"
  card: "8px"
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
    backgroundColor: "{colors.primary}"
    textColor: "{colors.primary-foreground}"
    rounded: "{rounded.control}"
    padding: "0 16px"
    height: "40px"
  button-outline:
    backgroundColor: "{colors.card}"
    textColor: "{colors.foreground}"
    rounded: "{rounded.control}"
    padding: "0 16px"
    height: "40px"
  field:
    backgroundColor: "{colors.card}"
    textColor: "{colors.foreground}"
    rounded: "{rounded.control}"
    padding: "0 12px"
    height: "40px"
  card:
    backgroundColor: "{colors.card}"
    textColor: "{colors.foreground}"
    rounded: "{rounded.card}"
    padding: "20px"
  nav-item:
    textColor: "{colors.muted-foreground}"
    rounded: "{rounded.control}"
    padding: "0 12px"
    height: "36px"
  nav-item-active:
    backgroundColor: "{colors.accent}"
    textColor: "{colors.foreground}"
---

# Design System: LipiParse

## Overview

**Creative North Star: "The Teal Ledger"**

LipiParse looks like a calm, well-kept ledger: ruled columns, a margin for marks, a tick beside every line that agrees and a ring round the one that does not. It is a place to check numbers, not to be sold to. The page is quiet so the data is loud, and the strongest colour on a working screen is the mark that says a row is proven or flagged.

The system is built for month-end work on a laptop and for a first-time user on a phone. Density is high in the grid and generous elsewhere. Inter carries Latin and figures; Noto Sans Gujarati and Noto Sans Devanagari carry the Indic scripts at a matching weight, so a narration in any script sits on the same baseline as the figures beside it.

There is exactly one light theme and one dark theme. There are no colour themes. The components follow shadcn/ui naming and shapes (card, badge, button variants, alert, tabs, sheet, switch), written as plain CSS on Tailwind v4 tokens with no shadcn or Radix dependency.

**Key Characteristics:**
- White cards with an 8px radius and a soft shadow on a faintly teal ground; no cards inside cards.
- Marks, not badges, for checks: a drawn tick or a ringed cross, never colour alone.
- One original beside one extraction, side by side on wide screens.
- Tabular figures everywhere; Indian digit grouping (2,13,530.00).
- Three scripts, one baseline.

## Colors

Restrained: cool neutrals with a hint of teal, one deep teal for the primary action, and semantic colours that appear only on checks and warnings. All tokens live in `frontend/app/globals.css` and are mapped to Tailwind colours with `@theme inline`.

### Primary
- **Ledger Teal** (`--primary` #0b6862, dark #2fd3c1 with #032d29 text): the primary action, the switch when on, the active nav icon, links. The focus ring is `--ring` (#0b7f78, dark #2fd3c1).

### Neutral
- **Background** (#f5f8f8): the page ground. **Card** (#ffffff): cards, header, fields.
- **Secondary / Muted / Accent** (#e8f1f1 / #eef3f3 / #e1efee): quiet buttons, recessed areas, hover and the active nav row.
- **Foreground** (#0e1c1f) and **Muted foreground** (#4f6165): two text roles. Muted foreground passes 4.5:1 on both Card and Background.
- **Border** (#dbe4e5) for card edges and table rules; **Input** (#84969a) for field borders, so a field still reads as a field (3:1).
- **Highlight** (#d3ebe8): the selected grid row, the matching line in the original, a search match. **Changed** (#ddf3e6): a cell edited since the last save.

### Semantic
- **Success** (#11744a) and **Destructive** (#b42318): check marks, the failed-cell ring and the failed-row tint, and destructive buttons. Dark mode lifts them to #4fd68e and #f97a6f.
- **Caution** (#8a5100, dark #f1b866): unsaved changes and period-mismatch warnings.

### Light and dark
Dark: background #0e1417, card #141c20, foreground #e3ebed, muted foreground #97a8ad, border #25323a, input #5d6f77, highlight #173b3a, changed #173527. Shadows become black at higher alpha. The mode is `data-mode="light|dark"` on `<html>`: a pre-paint script reads `?mode=`, then the saved `lp-mode` in localStorage, then the system preference. The header toggle switches it.

The original document (`--paper` #fffefa, ink #1f2321) stays a light page in both modes because it stands for a real page.

**The Marks Over Colour Rule.** A check is never communicated by colour alone: ok is a drawn tick, fail is a cross inside a ring, and the failing cell carries its own ring. Remove the colour and the state must still read.

**The One Flag Rule.** On a working screen the only saturated warm colour is the flag on a failing row. Teal is for the action; everything else is neutral.

## Typography

**Font:** Inter for Latin and figures, Noto Sans Gujarati and Noto Sans Devanagari for Indic text (with system-ui, sans-serif). The browser picks a font per glyph; set `lang` on narrations so Indic shaping is right.

### Hierarchy
- **Display** (600, clamp(2.25rem, 5vw, 3.5rem), 1.08, -0.02em): the landing headline only. One word may carry the highlight underline.
- **Headline** (600, 1.5rem to 1.75rem): section titles on public pages, page titles in the workspace.
- **Title** (600, 1rem): card titles.
- **Body** (400, 0.9375rem, 1.55): tabular figures on. Measure 52 to 62ch for prose.
- **Label** (500, 0.8125rem): column headers, field labels, badges. Sentence case; never uppercase with tracking.

**The Tabular Rule.** Every number sits in a right-aligned column with tabular figures and Indian grouping, two decimals for money.

## Layout

A sticky header, a 240px sidebar in the workspace, and a main column. Cards sit on a 16px gap; landing sections are separated by a rule and 64px. The job view puts the original (left) beside the data card (right), with Checks and Revisions cards below the data. Editor mode hides the original. Everything is on a 4px scale.

Under 1024px the sidebar and public nav move into a menu sheet opened from the header. Under 640px grids become one column, the header email is hidden (the avatar stays) and tables scroll inside their card rather than shrinking text below 12px. No page scrolls horizontally at 375px.

## Elevation & Depth

Cards carry a 1px Border and a soft two-layer shadow (`--shadow`); small controls use `--shadow-sm`. The header is a solid card colour with a bottom border, no blur. The menu sheet and the toast are the only overlays. The original document sits in a recessed frame so it reads as a page laid on the desk.

## Shapes

An 8px radius on cards, buttons and fields (`--radius: .5rem`). Pills (999px) are for badges, the revision label and the switch. The ring round a failing cell is also 8px and meant to look like a pencil circle. Marks are 20px: a tick for ok, a cross in a circle for fail. Avatars are circles.

## Components

### Buttons
- 40px high (32px small, 48px large), 16px padding, 500 weight, 8px radius.
- **Primary** (teal fill), **Outline** (card fill, border), **Ghost** (no border, accent on hover), **Destructive** (destructive fill, used only to confirm a deletion).
- **Focus:** 2px ring in `--ring`, 2px offset. Icon-only buttons have an `aria-label`.

### Fields and search
- Card fill, 1px Input border, 40px high. Labels sit above. Errors are a short line under the field (`field-error`), linked with `aria-describedby`, and the field gets `aria-invalid`. Search shows its icon inside, with 34px of left padding so the icon never covers the text. Cards side by side are the same height.
- **Switch:** 40x24 pill, teal when on. **Check:** native checkbox with the accent colour.

### Cards
- `card`, `card-header` (title and description), `card-content`. Used for every pane: upload, job details, data, checks, revisions, settings, plans, landing steps and facts.

### Badges and alerts
- Badges are small pills for status words (First release, Planned, Revision 1, Sample data). **Alerts** (default, destructive, warning) carry a title and text, used for confirmations, conflicts and the period-mismatch warning.

### The data grid
- Header row 13px label. Mark column first, then row number, date, narration, then right-aligned numeric columns.
- Selected row: Highlight. Failed row: destructive tint plus a ringed cell. Changed cell: Changed tint until the next save.
- Cells are directly editable; Enter commits, an invalid number reverts with a message.

### Original document
- A light page with the document text, a ruled table or the image. The matching line is highlighted when a grid row is selected. Always read-only.

### Check list
- Failing checks first, each with a mark, a plain statement ("Row 7: balance does not match") and the numbers behind it. Selecting one selects the row. Passing summary last.

### Navigation and the user
- Public header: logo, text links (Bank statements, Invoices, Audit ledger, Pricing, Contact), the light/dark toggle, Sign in and one primary Upload button. Workspace: 240px sidebar with Upload, Current job, History and search, Tools, Account, and the signed-in user at the foot. A chevron button at the top of the sidebar (`aria-expanded`) collapses it to a 56px icon rail: the words are visually hidden but stay as each item's name, every item gets a tooltip, and the choice is kept in `localStorage` (`lp-side`). Under 1024px the menu sheet is used and the choice is ignored. The layout changes at once (no width animation); only the chevron turns (240ms, transform), and not at all under reduced motion.
- The user appears as an avatar plus email in the header, the sidebar foot, the menu sheet and the Account card in Settings. The avatar is the Google profile photo from the ID token's `picture` claim, accepted only as https on `lh3.googleusercontent.com` and loaded with `referrerpolicy="no-referrer"`; otherwise, or if it fails to load, it is the first letter of the email.

### Contact form (firms)
- A landing section at `/#contact`, linked from the public nav, the footer and the pricing page. Fields: firm name, your name, email, phone (optional), pages per month (optional), message. Submit opens the user's email app with a `mailto:` link to `contactEmail` from `public/config.json`. When that key is empty the fields and the button are disabled and the form says enquiries are not set up yet.

## Motion

Motion explains a change of state. It is added where a user would otherwise miss that something happened. The page is still while the user is reading or typing. CSS only; no animation library.

**Tokens.** Easing: `cubic-bezier(0.22, 1, 0.36, 1)` (`--ease`). Durations: 120ms feedback (`--t-feedback`), 160ms entering or leaving (`--t-enter`), 240ms guided movement (`--t-guide`), 400ms at most for a settle (`--t-settle`). Properties: colour, background, border colour, opacity, transform, `scale` (press), and box-shadow for rings. Never width, height, margin, top or left.

**Where motion is used**
1. **A check clearing.** When an edit turns a failing row into a passing one, the cross cross-fades to a tick, the row tint fades out, the ring retracts, and the status line changes with a short fade and rise. This is the product's proof moment.
2. **A check failing.** The reverse, with a single fade; no shake or pulse.
3. **Row selection.** Tint changes in 120ms; the original scrolls the matching line into view over 240ms and its highlight fades in.
4. **Committing a cell edit.** The cell takes the Changed tint; the "Unsaved changes" pill enters with a fade and 4px rise (`@starting-style`).
5. **Saving a revision.** The new revision enters at the top of the list; the toast rises and fades in, holds, fades out.
6. **Uploading and running.** Drag-over changes the drop zone in 120ms. A running job shows one hairline sweep **only while it is running**. Queued jobs show text and a clock, not motion.
7. **View changes and tabs.** A new page fades in over 240ms (`--t-guide`) with a 10px rise; the header and sidebar stay still, so only what changed moves. The Split view / Editor control is a segmented tab: one thumb slides between the two (240ms, transform only), and the original and data columns re-run the same entrance. The current item in the workspace sidebar (a thumb) and in the public nav (a 2px underline) slides to the new link in 240ms (`components/SlideNav.tsx` measures the current link and sets custom properties; CSS moves a pseudo-element). In the menu sheet, which is already sliding in, the thumb grows in instead. No per-element stagger.
8. **Light and dark.** Switching mode crossfades surface colours over 160ms (`.mode-fade` on `<html>` for the duration of the switch). Never a flash.
9. **Controls and press.** Colour and background transitions of 120ms. Press feedback is a quick scale while the pointer, finger, Enter or Space is down, easing back over the same 120ms: 0.95 on buttons, icon buttons, segmented tabs and quiet links; 0.98 on wider targets (nav links, check rows, the drop zone, checkboxes, the brand); 0.9 on the switch thumb. A pressed table or grid row tints at once. It uses the `scale` property so it never fights another transform. Disabled controls and `aria-disabled` items get no press, and focus rings are untouched.
10. **The landing.** The hero copy arrives first, the sample statement 120ms after it. Then the one authored moment: sample row 7 corrects itself (the balance changes and its check clears as in rule 1), with Replay to repeat it. Content is fully visible without any of this.
11. **Landing scroll reveal.** Below the hero, section heads, cards, list items, the contact form and the closing call to action ease in (opacity and a 16px rise, 240ms) as they enter the viewport, and again each time they re-enter: rising from below when scrolling down, dropping from above when scrolling back up. Siblings stagger in 70ms steps (wrapping every four), on the way in only. `components/Reveal.tsx` tags the elements and an `IntersectionObserver` marks the ones on screen, so it works in every browser and does not rely on `animation-timeline`. It is armed by the visitor's first scroll, so without script, before any scroll, in print, for crawlers and in a full-page screenshot taken at load nothing is hidden. It never hides an element that holds focus or an anchor target (such as `#contact`), and it changes only opacity and transform, so there is no layout shift. Off under reduced motion and in print.

**Not wanted.** Parallax, floating or breathing elements, looping decoration, bouncy springs, hover scaling of cards, animated counters on static facts, skeleton shimmer on content that loads in under a second.

**Reduced motion.** With `prefers-reduced-motion: reduce` all animations, transitions, press scaling, the scroll reveal and smooth scrolling are off (the tab thumb and nav marks jump to the new item); the running sweep becomes a still bar. State still changes at once and is carried by the mark and the text. The landing demo shows its end state, and Replay swaps instantly.

**The Explain-A-Change Rule.** If removing an animation would not make a user wonder what just happened, remove it.

**The Honest Loop Rule.** Nothing loops unless the thing it represents is genuinely in progress right now.

## Do's and Don'ts

### Do:
- **Do** keep the original and the data side by side when the screen is wide enough.
- **Do** carry every status in a drawn mark plus text; colour only reinforces it.
- **Do** set `lang="gu"` or `lang="hi"` on Gujarati and Hindi text.
- **Do** right-align figures with tabular numerals and Indian grouping, two decimals for money.
- **Do** use the shadcn token names for any new colour; add it to both the light and the dark block.
- **Do** label demo data as sample data, and features that do not exist yet as Planned.
- **Do** write errors as the problem plus the recovery ("Enter a number, for example 2,13,530.00").

### Don't:
- **Don't** add colour themes or theme swatches; there is one light and one dark theme.
- **Don't** use gradients, glows, blur, gradient text or emoji.
- **Don't** use a side-stripe accent border on cards or rows, or nest cards inside cards.
- **Don't** invent customer counts, ratings, prices, contact addresses or compliance claims; none are confirmed.
- **Don't** put a fill on a failing row that competes with the ring and mark.
- **Don't** animate layout properties, loop decoration, or stagger entrances.
- **Don't** shrink table text below 12px on small screens; scroll the table instead.
