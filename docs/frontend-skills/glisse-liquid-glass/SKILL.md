---
name: glisse-liquid-glass
description: Use Glisse (Apple Liquid Glass for the web) in React projects — install it, use its glass components (Button, Switch, Slider, TabBar, menu, search, segmented control, Glass), tune the refraction, and ship a frosted-glass fallback for Safari/Firefox. Use when building or restyling UI with glass effects.
---

# Glisse — Liquid Glass for the web

> Library: **Glisse** by Kelvin Zhang — https://github.com/0kzh/glisse (MIT, v0.5.0, repo created 2026-10-23)
> Docs with live examples for every component: https://glisse.kelvinzhang.ca/
> What it is: a faithful implementation of Apple's Liquid Glass (iOS 26) for the web, as React components. No WebGL — the refraction is done with SVG filters (`feDisplacementMap`) + CSS.

## When to use this skill

Use it when the task asks for glass / Liquid Glass UI, or when restyling a React project's controls (tab bar, buttons, sliders, switches, menus, search) with a glass look. **React only** — do not use Glisse in a Vue, Svelte or vanilla project; for those, implement the same look with plain SVG `feDisplacementMap` + CSS instead.

## 1. Install

```bash
npm install glisse
```

Styles come with the components — no separate CSS import is needed.

## 2. Usage (verified from the official README)

```tsx
import { Button, Switch } from "glisse";

function Settings() {
  return (
    <div>
      <Switch aria-label="Wi-Fi" defaultChecked />
      <Button variant="filled">Continue</Button>
    </div>
  );
}
```

- Available components (see the docs site for the full list and current props): `Button`, `Switch`, `Slider`, `TabBar`, `Glass`, menu, search, segmented control.
- The glass refracts the wallpaper behind it. Dragging the wallpaper under the glass bends the light; holding a tab, slider or switch lifts it into a lens.
- Tune the effect with the documented dials: **bend, dispersion, frost, rim** (see the docs playground for the ranges).
- Wrap the glass UI in a backdrop container as shown in the docs (`data-glisse-backdrop` on the wrapper div) so the components know what to refract.

## 3. Rules — read before writing code

1. **Check the docs first.** The library is at v0.5.0 and the API can change. Before using a component or a prop, open https://glisse.kelvinzhang.ca/ and confirm it exists there. **Never invent props or component names.**
2. **Chromium-only refraction.** The bend effect renders only in Chrome/Edge/Arc (SVG filters inside `backdrop-filter`). On **Safari and Firefox the same components fall back to frosted glass** (blur, no bend). Always design the UI so it still looks good as plain frosted glass — never rely on the bend for legibility or layout.
3. **Legibility first.** Text on glass must stay readable: keep the frost high enough and the contrast at WCAG AA (4.5:1). If text sits over a busy wallpaper, add a solid layer behind the text, not just glass.
4. **Use it sparingly.** Glass is expensive (per-frame SVG displacement). Apply it to **a few focal surfaces** (tab bar, main controls, one panel) — not to every card, list row and button on the page. Test scrolling performance after adding it.
5. **Small page first.** Because the library is young (v0.5.0, no 1.0 yet), integrate it on one screen first, verify, then extend. Pin the installed version in `package.json` so a later release cannot silently change the look.
6. **Accessibility.** Every interactive glass component keeps its native semantics: real `<button>`, `aria-label` on icon-only controls, visible focus states, keyboard operable. Glass must never remove a focus ring or a label.

## 4. Verification checklist (run before finishing)

- [ ] `npm install glisse` done, version pinned, build passes with no new warnings.
- [ ] Effect visible in Chrome: dragging the background bends the light, holding a slider/switch lifts it into a lens.
- [ ] Same screen checked in Firefox (or Safari): frosted glass only, still readable, layout intact.
- [ ] No `linear` easing on glass motion; animations ≤ 300 ms (see the UI design laws skill).
- [ ] Text contrast ≥ 4.5:1 on every glass surface; focus states visible.
- [ ] Scrolling stays smooth after adding glass (no jank on the target machine).
- [ ] No WebGL code was added; the effect comes from Glisse only.
