# Design system of the website

The website (`web/`) follows one small design system so that every page looks and behaves
the same. The values live in two places that must stay equal:

- `web/src/styles/tokens.css`: CSS variables (`--fq-...`) for our own CSS and SVG graphics
- `web/src/theme.ts`: the Mantine theme (colours, font, radius, shadows, spacing)

Light theme only (decision 125). The look is calm and factual: a freight price is a business
document, not an advertisement.

## Colours

| Token | Value | Use |
|---|---|---|
| navy | `#0F2A44` | header, hero, footer backgrounds; headings on light backgrounds |
| primary | `#1F5FAD` | buttons, links, active states, focus ring, route dots, goods on the truck floor |
| accent teal | `#14A3A3` | graphics only: route line, progress, icons on navy, "Fastest" marker |
| amber | `#F2A541` | backgrounds and badges only ("Cheapest" badge, hints); never as text colour |
| success | `#2E9E5B` | graphics and fills (ticks, approved); text uses success-text |
| warning | `#B7791F` | graphics and fills (being checked); text uses warning-text |
| danger | `#C2413B` | errors, destructive buttons, error text |
| background | `#F5F7FA` | page background |
| surface | `#FFFFFF` | cards, form fields, dialogs |
| border | `#E3E8EF` | card and table borders, dividers, truck floor |
| text | `#1B2430` | body text |
| muted | `#5B6776` | secondary text, captions, table headers |

Derived colours (needed because teal, success and warning are too light for text on white):

| Token | Value | Use |
|---|---|---|
| teal-text | `#0E7C7C` | teal-coloured text (links on teal badges) |
| success-text | `#237A46` | "Accepted", "Approved" text and badge text |
| warning-text | `#8F5E14` | "Being checked" text and badge text |
| primary-bg | `#E8F0FA` | light primary badge and selected card background |
| success-bg | `#E6F4EC` | success badge background |
| warning-bg | `#FBF1E2` | warning badge background |
| danger-bg | `#FBEFEE` | danger badge background |
| teal-bg | `#EEF9F9` | teal badge background |
| footer-muted | `#C9D6E5` | secondary text on navy |
| input-border | `#8A96A5` | form field borders (3:1 against white for form controls) |

### Contrast (WCAG 2.2 AA)

Text needs 4.5:1, large text and graphics that carry meaning 3:1. Every pair the website
uses was calculated with the WCAG relative-luminance formula (script in
`docs/learning/phase-11.md`, "Design upgrade"):

| Use | Foreground | Background | Ratio | Needed |
|---|---|---|---|---|
| Body text | text `#1B2430` | surface `#FFFFFF` | 15.65:1 | 4.5:1 |
| Body text on page | text `#1B2430` | background `#F5F7FA` | 14.58:1 | 4.5:1 |
| Secondary text | muted `#5B6776` | surface `#FFFFFF` | 5.76:1 | 4.5:1 |
| Secondary text on page | muted `#5B6776` | background `#F5F7FA` | 5.37:1 | 4.5:1 |
| Secondary text on border grey | muted `#5B6776` | border `#E3E8EF` | 4.68:1 | 4.5:1 |
| Links, outline buttons | primary `#1F5FAD` | surface `#FFFFFF` | 6.37:1 | 4.5:1 |
| Links on page | primary `#1F5FAD` | background `#F5F7FA` | 5.93:1 | 4.5:1 |
| Filled button | `#FFFFFF` | primary `#1F5FAD` | 6.37:1 | 4.5:1 |
| Header, hero, footer | `#FFFFFF` | navy `#0F2A44` | 14.63:1 | 4.5:1 |
| Footer secondary text | footer-muted `#C9D6E5` | navy `#0F2A44` | 9.92:1 | 4.5:1 |
| Teal on navy (hero icons, large text) | teal `#14A3A3` | navy `#0F2A44` | 4.74:1 | 4.5:1 |
| Danger text / filled danger button | danger `#C2413B` / `#FFFFFF` | `#FFFFFF` / danger | 5.11:1 | 4.5:1 |
| Teal text | teal-text `#0E7C7C` | surface `#FFFFFF` | 5.01:1 | 4.5:1 |
| Success text | success-text `#237A46` | surface `#FFFFFF` | 5.32:1 | 4.5:1 |
| Warning text | warning-text `#8F5E14` | surface `#FFFFFF` | 5.56:1 | 4.5:1 |
| Badge primary | primary `#1F5FAD` | primary-bg `#E8F0FA` | 5.54:1 | 4.5:1 |
| Badge success | success-text `#237A46` | success-bg `#E6F4EC` | 4.70:1 | 4.5:1 |
| Badge warning | warning-text `#8F5E14` | warning-bg `#FBF1E2` | 4.97:1 | 4.5:1 |
| Badge danger | danger `#C2413B` | danger-bg `#FBEFEE` | 4.54:1 | 4.5:1 |
| Badge teal | teal-text `#0E7C7C` | teal-bg `#EEF9F9` | 4.66:1 | 4.5:1 |
| Badge amber ("Cheapest") | text `#1B2430` | amber `#F2A541` | 7.63:1 | 4.5:1 |
| Badge neutral | text `#1B2430` | border `#E3E8EF` | 12.71:1 | 4.5:1 |
| Graphic: route line | teal `#14A3A3` | map land `#FFFFFF` | 3.09:1 | 3:1 |
| Graphic: pickup/delivery dots | primary `#1F5FAD` | map land `#FFFFFF` | 6.37:1 | 3:1 |
| Graphic: goods on truck floor | primary `#1F5FAD` | floor `#E3E8EF` | 5.17:1 | 3:1 |
| Graphic: focus ring | primary `#1F5FAD` | surface `#FFFFFF` | 6.37:1 | 3:1 |
| Form field border | input-border `#8A96A5` | surface `#FFFFFF` | 3.01:1 | 3:1 |

Not allowed (fail): teal `#14A3A3` as text on white (3.09:1), success `#2E9E5B` as text
(3.41:1), warning `#B7791F` as text (3.64:1), amber `#F2A541` as text (2.05:1).
Colour is never the only signal: badges have a text, the route has two labelled dots,
the quote status has a word and an icon.

## Typography

- **Inter**, self-hosted from the npm package `@fontsource/inter` (weights 400, 500, 600,
  700; Latin subset). The font files are part of our build and come from our own server.
- **No Google Fonts and no other external CDN.** Loading a font from Google's servers sends
  the visitor's IP address to Google before any consent. German courts have ruled this a
  breach of the GDPR and awarded damages (LG München I, judgment of 20 January 2022,
  3 O 17493/20). Self-hosting avoids the transfer completely, and the site keeps working
  without any third party (it also makes "no tracking" in the privacy text true).
- Fallback stack: `Inter, system-ui, -apple-system, "Segoe UI", Roboto, sans-serif`.
- Figures: `font-variant-numeric: tabular-nums` for amounts, so columns line up.

Type scale (rem, 1 rem = 16 px):

| Role | Size | Weight | Line height |
|---|---|---|---|
| Display (hero) | 2.5 (40 px), 1.875 on phones | 700 | 1.15 |
| h1 | 2 (32 px) | 700 | 1.2 |
| h2 | 1.5 (24 px) | 600 | 1.25 |
| h3 | 1.25 (20 px) | 600 | 1.3 |
| h4 | 1.0625 (17 px) | 600 | 1.35 |
| Body | 1 (16 px) | 400 | 1.55 |
| Small | 0.875 (14 px) | 400 | 1.5 |
| Caption | 0.8125 (13 px) | 500 | 1.4 |
| Total amount on quote card | 2 (32 px) | 700 | 1.1 |

## Spacing, shape, depth

- **8 px grid**: spacing steps 4 (half step for icons), 8, 16, 24, 32, 48, 64 px
  (Mantine `xs` 8, `sm` 16, `md` 24, `lg` 32, `xl` 48).
- **Radius**: 8 px for inputs, buttons, badges, small cards; 12 px for cards, dialogs and
  panels.
- **Shadows**, two soft levels only:
  - level 1 (cards at rest): `0 1px 2px rgba(15, 42, 68, .06), 0 1px 3px rgba(15, 42, 68, .08)`
  - level 2 (hover, sticky summary, dialogs): `0 4px 12px rgba(15, 42, 68, .10), 0 2px 4px rgba(15, 42, 68, .06)`
- **Max content width** 1200 px, side padding 16 px on phones, 24 px from 768 px.
- Breakpoints tested: 360 px (phone), 768 px (tablet), 1280 px (desktop).

## Icons and illustrations

- Icons: **lucide-react** (ISC licence, open source), 20 px in text, 24 px in cards,
  stroke 1.75. Icons next to a text are `aria-hidden`; an icon-only button has an
  `aria-label`.
- Illustrations are our own simple SVGs in `web/src/graphics/`: empty states (no quotes,
  queue empty, being checked) and the packaging pictures (EUR pallet, half pallet,
  industrial pallet, Gitterbox, carton). Two to three flat colours from the tokens, no
  gradients, no text inside.
- Germany map: outline derived from Natural Earth (public domain), simplified and bundled
  (`web/src/graphics/germanyOutline.ts`); no map tiles, no external map service.
- **Never**: stock photos, third-party logos, partner logos, invented statistics,
  testimonials or ratings.

## Motion

- Transitions of 150-250 ms, easing `cubic-bezier(.2, 0, 0, 1)`: step changes in the
  form, card hover/expand, toasts, the route line drawing itself once.
- Skeleton loaders (grey blocks in the shape of the content) instead of spinners.
- `prefers-reduced-motion: reduce` switches every animation and transition off
  (global rule in `tokens.css`, plus `respectReducedMotion` in the Mantine theme).

## Page frame

- Sticky header (navy): company name from the API (`/reference/company`), navigation by
  role, language switch DE/EN, account menu. Footer (navy): address, register and VAT id
  from the API, links Impressum, Datenschutz, AGB.
- Page titles: `<page> · <company>`, e.g. "Request a quote · <company>"; favicon
  `web/public/favicon.svg` (a simple truck shape in navy and teal).
- Company data only from the API, never written into the website code.

## Content rules

- Trust points only when true: prices from the current price list, VAT shown separately,
  quotes valid for the number of days in the rules, free and non-binding, checked quotes
  answered within the review target from `config/api.yaml`.
- Shipment-type limits (groupage, part load, full truck) and other numbers come from the
  API (`/reference/form-options`), never from the website code.
- "Free and non-binding - nothing is booked until you click Accept" next to every submit
  and accept button. No online payment, no hand-over to an external booking site.

## Print

Quote pages print without header, footer, navigation and buttons; option cards stay
side by side where the page allows, amounts in black.
