# Parent Care Companion — Frontend

## Run locally
```bash
pip install -r requirements.txt
streamlit run app.py
```
Styling now lives in `theme.py` (colours, fonts, background art). `app.py` holds the screens and logic.

## Updated in this version
- Supplied family-care photo is used as a full-width background with text layered over it on the welcome page.
- More consistent card padding and minimum heights, with slightly larger typography.
- Removed the manual Pending / Taken dropdown from the child's medicine management page.
- Medicine status is updated by parent confirmation in the parent interface or parent chat demo responses.
- Child dashboard displays the changed status from the same demo app state.

## Prototype limitations
This is a Streamlit prototype. Updates across two separate phones/browser sessions require the team's shared backend and authenticated API. Parent message recognition currently uses simple phrase matching, not a production Urdu language model. Voice recording is captured but needs speech-to-text and AI response integration.


## Version 4 visual refresh
- Welcome hero now spans the browser width and viewport height, with the existing family photo using cover sizing.
- Dashboard styling refreshed with a sage/forest-green palette, cleaner DM Sans typography, softer cards, and consistent spacing.
- Existing app flows and prototype behavior are retained.


## Version 5 visual enhancement
- Added subtle sage, cream, and botanical-inspired background gradients and low-contrast circular line patterns across the non-welcome screens.
- Softened cards with translucent white surfaces, gentle shadows, and a light blur while preserving readability.
- Added dashboard bar charts for medicine confirmations and check-in responses, using the current demo session data.
- Added a check-in response chart to Check-in History.
- Added a simple medicine progress indicator to the Parent view.
- Charts are visual summaries of prototype data, not clinical measurements or medical advice.


## Version 6 visual redesign
- New vivid emerald palette with amber, sky, coral and violet accents; single consistent design system (old terracotta/sage layers removed).
- Page background: soft gradient glows plus low-opacity botanical leaves, rings, dots, hearts and plus signs on every screen.
- Charts now appear at the top of the dashboard: two donut charts (medicine progress, check-in responses) and a weekly medicine bar chart. Earlier days in the weekly chart are sample data; today is live.
- Four KPI tiles and one colour-coded status banner (green / amber / red) replace the stacked hero cards.
- Fixed empty white card shells (cards now wrap their content); journal is sorted by time.
- Deep-green sidebar with Material icons; larger body text (14px minimum on the dashboard).
- Urdu: Noto Naskh Arabic font fallback and right-to-left text on the setup screens.
- Parent screen: big colour-coded answer tiles, progress ring, wider touch targets.
- Welcome page: language buttons sit inside the photo; the photo is only loaded on that page (faster screens).
- User-entered text (medicine names, chat) is HTML-escaped.
- Requires Streamlit 1.40+.


## Version 7 - image icons instead of emoji
- All emoji were replaced with image icons. PNG files live in `assets/icons/` (loaded by `icons.py`).
- Provided PNGs: logo, pill, unwell (thermometer), good (smiley), chat, lock, bell, clock, role_child, role_parent.
- Icons without a PNG yet (link, mic, phone_missed, check, sun, sunrise, sunset) use a simple built-in drawing. To replace one, add `assets/icons/<name>.png` (transparent, about 256x256) and it is picked up automatically.
- Credit the icon/photo sources in your report if their licence requires attribution.
