---
name: anti-ai-slop
description: "Make a website look designed, not AI-generated. Use when building a new page, landing or site, or when reviewing an existing page for AI slop (purple gradients, three identical cards, generic layouts). Distills the checkable rules of Hallmark (Nutlope/hallmark) and Impeccable (pbakaus/impeccable); for the full systems, install those repos. Never invent metrics, quotes or logos."
---

# Anti-AI-Slop

A website built by an AI with no other guidance converges on the same look:
Inter everywhere, purple-to-blue gradient hero, three identical cards, eyebrow
above every heading, tracked-capital labels, one italic word in a headline,
a rounded-square icon tile above every heading, cards nested in cards, gray
text on colored backgrounds, an email sign-up at the end of every page.
This skill stops that. It is a floor plus a checklist, not a style: above
the floor, the design is yours.

## When to use

- Building a new page, landing page or site from scratch.
- Reviewing or fixing an existing page that "looks AI-made".
- The user says: slop, AI slop, "ça fait IA", "on dirait un site fait par IA".

## When NOT to use

- Do not restyle an existing design unless the user asks for a redesign
  or an audit. A fix request ("change this button") is done in the
  project's own system, not by re-theming the page.
- Do not apply these rules to a locked design system (`DESIGN.md` /
  `design.md` at the root overrides everything below).

## The Floor — hard rules, never waivable

Apply to every page you build or redesign. Check each one before handing back.

1. **Tokens only.** Every colour and every font goes through a token
   declared at `:root` (or a declared theme block). No literal colour or
   `font-family` past the token block.
2. **No purple-to-blue gradient.** Never as a hero background, never as
   the page's main colour story. Pick one real palette: one dominant
   colour + one signal colour, the rest neutrals.
3. **No card inside a card.** One level of cards, maximum. No icon tile
   in a rounded square above every heading.
4. **No eyebrow, no tracked capitals.** No small label sitting above a
   heading, no `letter-spacing` labels in capitals or small caps. Labels,
   captions, table heads, tags and nav links use the body face, a step
   smaller, sentence or lower case, untracked.
5. **No italic word inside a roman heading.** Headings are one weight,
   one colour.
6. **No invented proof.** Never an invented metric, testimonial, logo
   wall, case-study count or quote. A number, quote or logo not given by
   the user is absent, never made up. Use a placeholder slot instead.
7. **No three identical cards.** Never a row of three same-size cards
   with the same structure (icon + title + one line). Vary the
   composition: one big element + supporting ones, a table, a list, a
   single strong visual.
8. **Hero fits one screen.** Headline (7 words max), one sentence
   (12 words max) and the primary action are all visible at 1280×800
   without scrolling.
9. **About 80 words per screen.** Fullness comes from scale and pictures,
   never from more words. Max ~450 visible words on a whole page.
10. **One idea per screen.** Each section carries one thing: the real
    product, a real photo, a real price, one action. No section that
    exists only to fill space.
11. **Real pictures, not decoration.** Show the real product, real
    screenshots or real photos, big. Never a stock illustration, a drawn
    illustration, an empty colour wash, or a row of counting marks.
    Credit library photos in the footer.
12. **Motion is restrained.** Never `transition: all`. Never animate
    `width`, `height`, `top` or `left` — `transform` and `opacity` only.
    Every animation has a `prefers-reduced-motion: reduce` fallback, and
    content is visible with scripting off.
13. **Accessible by default.** Every interactive element has
    `:focus-visible`, appearing instantly. Body text 16px or more.
    Contrast WCAG AA (4.5:1 for text).
14. **No layout breakage.** `overflow-x: clip` on `html` and `body`
    (never `hidden`, never `100vw`). Image-bearing grid tracks use
    `minmax(0, 1fr)`; display heads carry
    `overflow-wrap: break-word; min-width: 0`.
15. **No fake interactivity.** Never a form that says "thanks" without
    sending anything, never a button that does nothing, never a dead
    email sign-up band at the end of every page.
16. **No decorative junk.** No middle-dot-joined meta strings, no arrows
    glued to link text, no decorative status dots, no emoji as an icon,
    no hand-drawn browser or OS window.

## The slop tells — audit checklist

When reviewing an existing page, flag every tell below, rank them, fix
in this order. A page with zero tells left passes.

- [ ] Inter (or system sans) used for everything, no type voice
- [ ] Purple-to-blue gradient anywhere
- [ ] Three identical cards in a row
- [ ] Eyebrow label above a heading
- [ ] Tracked-capital / small-caps labels
- [ ] One italic or one coloured word inside a headline
- [ ] Rounded-square icon tile above each heading
- [ ] Cards nested inside cards
- [ ] Gray text on a coloured background
- [ ] Generic hero: "Boostez votre business" + "La solution tout-en-un"
      or any equivalent vague claim
- [ ] Email sign-up band at the bottom of the page
- [ ] Invented stats ("+10 000 clients", "98% satisfaits") with no source
- [ ] Same layout as every other AI page: hero → 3 cards → features →
      testimonial → pricing → FAQ → footer CTA
- [ ] Buttons that do nothing / forms that post nowhere
- [ ] Cramped padding, skipped heading levels, text overflowing on mobile

## Fix flow

1. **Audit first.** List the tells found, most visible first. Do not
   rewrite yet.
2. **Material before style.** Ask once (or infer and state it): what is
   the one real thing to show (product, photo, price, number), who is it
   for, what is the one action the page must drive? "Clean and modern"
   is not a tone — pick an extreme (editorial, brutalist, soft,
   utilitarian, luxury, playful, technical, austere).
3. **Rebuild around one signature.** The strongest real thing, shown at
   its best, on the first screen: the product doing its one job, a real
   photo, a price set huge because it is the offer.
4. **Re-check.** Run the Floor (above) and the tells checklist again.
   Zero tells left, zero Floor violations. Test at 1280×800 and at
   mobile width; check every button and every link actually works.
5. **Browser check, when available.** If `agent-browser` is installed,
   open the page, snapshot it, click the primary action and confirm it
   does something. A click that fails (hidden, disabled, covered
   element) is a bug, not a pass.

## Upstream tools (install these for the full systems)

These repos are free and open source. This skill is a standalone
distillation of their checkable rules; the full systems do more
(themes, scripts, live browser checks, SEO audits).

| Tool | What it is | Install | Codex |
| --- | --- | --- | --- |
| Hallmark | Anti-slop design skill, 50 themes, `sloplint` browser checks, `/hallmark redesign` and `/hallmark audit` | `npx skills add nutlope/hallmark -g` (Node 18+) | `~/.agents/skills/hallmark`, invoke `$hallmark` |
| Impeccable | Design vocabulary + 62-rule slop detector + `critique` / `audit` reviews, 24 commands (`polish`, `bolder`, `quieter`…) | `npx impeccable install`, then `$impeccable init` per project | `~/.agents/skills/impeccable`, invoke `$impeccable` |
| Agent Browser | Browser automation CLI for agents: open, snapshot, click by ref, verify the result | `npm install -g agent-browser` then `agent-browser install` | CLI, usable from any agent; skill via `npx skills add vercel-labs/agent-browser` |
| Claude SEO | SEO audit plugin: technical SEO, Core Web Vitals, schema, E-E-A-T, AI search (GEO) | Claude Code only: `/plugin marketplace add AgriciDaniel/claude-seo` then `/plugin install claude-seo@agricidaniel-claude-seo`, then `/seo setup` | Not a Codex skill — Claude Code plugin |

## Sources

- Hallmark — Nutlope/hallmark, MIT, SKILL.md v2.0.0 (Floor, gates,
  `sloplint`). https://github.com/Nutlope/hallmark
- Impeccable — pbakaus/impeccable, Apache-2.0, 62 deterministic slop
  rules, 24 commands. https://github.com/pbakaus/impeccable
- Agent Browser — vercel-labs/agent-browser, Apache-2.0, Rust CLI.
  https://github.com/vercel-labs/agent-browser
- Claude SEO — AgriciDaniel/claude-seo, MIT, SEO plugin for Claude Code.
  https://github.com/AgriciDaniel/claude-seo

## Verification checklist (for Codex, after any build)

- [ ] Floor rules 1–16: all pass, no exceptions
- [ ] Tells checklist: zero tells left
- [ ] Hero: headline + sentence + action visible at 1280×800
- [ ] Every button and link works; no dead form
- [ ] Mobile width: no overflow, no clipped text
- [ ] No invented number, quote, logo or testimonial
