# Frontend design system options

Status: decision deferred (2026-12-19). The frontend currently uses its own design system, "The Working Paper" (`DESIGN.md`, tokens in `frontend/app/globals.css`), with Tailwind v4 mapped to those tokens and no third-party component library.

## Astryx (to revisit)

- Site: https://astryx.atmeta.com/
- What it is (from its landing page): an open-source design system from Meta, "fully customizable and agent ready", currently in **Beta**, built on React 19+ and StyleX, with ready-made themes.
- Not yet checked: licence text, whether StyleX builds under Next.js `output: 'export'` on GitHub Pages, bundle size, accessibility of its components, Gujarati/Devanagari rendering.

### Why it was not adopted now

- The product look is deliberately specific (ruled columns, tick and ringed-cross marks, flat surfaces, 2px radius, four colour themes plus light/dark derived from `--hue` and `--c`). A general kit would have to be overridden heavily.
- Beta software plus a new styling toolchain (StyleX) is a risk for a static-export build.
- The screens are few and specific (grid, split view, forms), so most of a full system would go unused.

### How to evaluate it later

1. Check licence and static-export support (a throwaway Next.js export build using one Astryx component).
2. Try one component (for example a dialog or menu) restyled with our tokens; compare against our own.
3. If only behaviour is wanted (menus, dialogs, tabs, focus management), compare with unstyled accessible primitives (Radix UI, React Aria) styled with our tokens.
4. Record the decision here and in `DESIGN.md` if the system changes.
