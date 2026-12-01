---
name: ui-design-laws
description: Apply Disney's 12 animation principles and the Laws of UX (Fitts, Hick, Miller, Doherty) when building or reviewing UI — animations under 300 ms, feedback under 400 ms, hit areas 44×44 px minimum, max ~7 items per group, no linear easing, WCAG AA contrast. Use when designing or polishing an interface.
---

# UI Design Laws

> Source: Instagram reel by Charles Liu (@charles.unemployed, co-founder @try.gleam), 2026-11-12 — https://www.instagram.com/reel/DfphRvFBx54/
> Credits in the reel: Raphael Salaja's userinterface.wiki, Disney's *The Illusion of Life*, Jon Yablonski's *Laws of UX*, Emil Kowalski (frequency of use).
>
> Purpose: every UI change in this project (pages, components, interactions, animations) MUST follow the rules below. They are not decoration — they are acceptance criteria. When a rule and a design preference conflict, the rule wins.

## When to use this skill

Apply it whenever you create or modify any user-facing UI: layout, components, buttons, forms, lists, cards, modals, toasts, loading states, navigation, dashboards, and any animation or transition. Before finishing a UI task, run the verification checklist at the end.

---

## 1. Motion — Disney's 12 principles of animation, applied to UI

1. **Squash & stretch** — elements compress slightly on impact and stretch in motion. This gives them weight. A button press should squash a few percent, not just change color.
2. **Anticipation** — a small pull-back before the big move, so the user sees it coming. E.g. a panel dips slightly before it slides open; a card lifts before it is dragged.
3. **Staging** — direct the eye to one thing at a time. One focal point per screen and per state. Never animate two competing elements at once.
4. **Pose to pose** — set the key poses (start / end states) and let the browser fill in the frames between. Define explicit start and end states for every transition; never animate from an undefined state.
5. **Follow through** — parts keep moving after the main body stops, then settle. A list item can overshoot a few pixels and settle; a drawer can bounce once, subtly.
6. **Slow in & slow out** — speed up and slow down; never move at a constant speed. No `linear` easing for UI motion. Use ease-out for entrances, ease-in for exits, ease-in-out for moves within the screen.
7. **Moving in arcs** — move along curves, not straight lines. Floating elements, toasts, dragged items and menus follow a slight curve.
8. **Secondary action** — a small flourish that backs up the main action. E.g. a checkmark draws in after a save completes; an icon tilts slightly when its button is pressed.
9. **Snappy timing** — duration sets the feel. **Keep UI animations under 300 ms** (micro-interactions 100–200 ms, transitions 200–300 ms). Anything slower feels sluggish.
10. **Exaggerated feedback** — push it past real so the moment lands. Feedback (success, error, selection) must be unmistakable: a clear color + icon + motion, not a 1 px border change.
11. **Solid drawing in 3D** — give flat things depth and volume. Use layered shadows, elevation and subtle perspective so interactive elements look pressable and stacked content reads as stacked.
12. **Overall appeal** — the sum of every detail, done with care. Spacing, alignment, contrast and typography must be consistent on every screen, not just the main one.

## 2. Laws of UX

- **Fitts's law** — bigger, closer targets are faster to hit. Primary actions are large and placed where the hand/cursor already is; destructive or rare actions are smaller and further away.
- **Bigger hit areas** — the clickable area can be bigger than it looks. Minimum touch target **44 × 44 px** (use invisible padding when the visible element is smaller). Never ship a 16 px icon as the only clickable area.
- **Hick's law** — more choices mean slower decisions. Limit visible options per screen/group (aim for ≤ 5 primary choices); move the rest behind a progressive disclosure (menu, "show more", tabs).
- **Miller's law** — we hold about 7 things in mind at once, so chunk information. Group lists, stats and form fields into chunks of 5–7 max; use headings and dividers between chunks.
- **Doherty threshold** — respond within **400 ms** or it feels slow. Every interaction must show feedback within 400 ms (optimistic update, skeleton, spinner). If the real work takes longer, show progress — never a frozen screen.
- **Postel's law** — accept messy input, give back clean output. Forms tolerate spaces, casing, accents and common typos; validate forgivingly and normalize silently; show clean, formatted results.
- **Jakob's law** — people expect your app to work like the apps they already use. Use standard patterns (top nav, back button, search icon, card grid, bottom sheet) instead of inventing new ones. Do not redesign a solved interaction.
- **Frequency of use** — the more often something is used, the less it should animate. Daily actions (navigation, list scrolling, tab switching) get minimal or no animation; rare moments (first success, onboarding, empty → filled state) may celebrate.

## 3. Text contrast (lesson from the reel itself)

The reel's creator apologized because his own on-screen text had bad contrast. Do not repeat it: body text must meet **WCAG AA contrast (4.5:1)** against its background. Never place light grey text on a light background or rely on color alone to convey meaning.

---

## Verification checklist (run before finishing any UI task)

- [ ] All animations ≤ 300 ms, no `linear` easing, arcs/curves used for movement.
- [ ] Every button/icon has a hit area ≥ 44 × 44 px.
- [ ] Feedback appears within 400 ms of every interaction (or a progress state is shown).
- [ ] No screen shows more than ~7 ungrouped items or more than 5 primary choices at once.
- [ ] One focal point per screen/state; no two competing animations.
- [ ] Text contrast ≥ 4.5:1 on all text; meaning is never conveyed by color alone.
- [ ] Standard patterns used for standard interactions (Jakob's law); any deviation is justified in a comment.
- [ ] Frequent actions animate minimally; celebrations are reserved for rare moments.
