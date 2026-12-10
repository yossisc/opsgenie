# Mobile rota portal

Single-file iPhone page for the Opsgenie rota portal. Visual shell comes from the trivia page (sticky header, gradient hero, filter pills, white cards, rose primary action, sky selection, slate canvas). Schedule behavior comes from `rota_portal/static`.

Send colleagues `mobile_html/index.html`. CSS and JavaScript are inside that file. It does not load a CDN, font, or icon pack.

## How a phone reaches the schedule

The HTML never holds an Opsgenie API key. It calls the existing portal on the Mac:

| Action | Method and path | Body |
| --- | --- | --- |
| Load a month | `GET /api/month?year=&month=` | — |
| One override | `POST /api/override` | `member`, `start`, `end`, `partial` |
| Several full shifts | `POST /api/override-bulk` | `member`, `shifts[]` of `id`, `start`, `end` |

Two ways to open it:

1. Reliable: on the Mac, from `rota_portal/`, run `ROTA_PORTAL_HOST=0.0.0.0 python3 server.py`. On the iPhone, Safari opens `http://<mac-lan-ip>:17001/mobile`. Same origin, so the connect card stays hidden.
2. AirDrop `index.html`. The phone shows **Connect to the rota portal**. Enter `http://<mac-lan-ip>:17001`. The address is saved in `localStorage` under `rotaPortal.apiBase`. The server allows cross-origin reads and posts so a file opened on the phone can call it.

The listener stays on `127.0.0.1` until `ROTA_PORTAL_HOST` is set. Do not put that host on the public internet. Override routes write to Opsgenie, and the portal has no login of its own.

`/mobile` is served by `rota_portal/server.py` from this folder. Restart the portal after pulling these files.

## Screen map

```text
sticky header
  logo, title, schedule / rotation (Final)
  period count, override count, refresh, server
  assigned-share bar
status line
connect card            shown for a file open, a bad address, or Server
month hero              prev, month input, next
filter card             search, person pills, multiple-shifts switch
7-column month map      tap a day to scroll the list
day cards               one button per on-call slice that touches that day
bottom bar              only while multiple shifts is on
bottom sheet            new owner, full shift or partial hours
```

Person colors match the web portal: Nadav amber, Dovid blue, Yossi red, Gabi violet, Eran orange, Avraham cyan, Unassigned gray, anyone else green. Chrome colors (sky, rose, amber, slate) are the trivia shell.

Today is the amber cell with a sky ring. An override keeps the blue bottom edge from the web calendar. There is no hover tooltip; the shift type is printed on the button, and the full range is in the sheet.

Search and person pills only hide rows. Counts in the header stay for the whole month.

## Same rules as the web portal

- Sunday-first month grid.
- A shift is drawn on every local day it overlaps. The label is clipped to that day. Midnight at the end of the day is shown as `24:00`.
- Tapping one day of a longer shift proposes that day's slice (`dayScopedOverrideRange`), using 24-hour chunks from the period start so an 08:00 handover stays 08:00 to 08:00. The sheet opens on **Partial hours** when that slice is not the whole period. **Full shift** still sends the original period start and end.
- Multiple shifts sends each selected period's full start and end. Partial hours is disabled there.
- The owner list is `teamMembers`, ordered by `defaultAssignableMembers`.
- The default owner is the first person who is not the current owner.
- Status text matches the web portal, including the Opsgenie alias and carved-overlap count.
- Back-forward cache (`pageshow` persisted) reloads the current month.
- Bulk results still reload and report `succeeded` / `failed` when the server returns `results` with a partial failure. The web `fetchJson` helper throws before that summary; this page keeps the summary.

## State

One `state` object: `year`, `month`, `periods`, `members`, `selectedPeriod`, `bulkMode`, `selectedPeriodIds`, plus mobile-only `memberFilter` and `query`.

Writes go to the portal. The only thing stored on the phone is the portal origin.

## Security

- No API key, token, or mailbox address is written into the HTML.
- `teamMembers` still arrives from `/api/month`, including usernames, because that is the existing portal payload.
- CORS is `*` on the portal so a local HTML file can call it. Keep the bind address on a trusted LAN.

## Reuse this shell

Copy the prompt below into a new chat. Replace the product section. Keep the constraints and the visual system so the next tool looks like this one and still fits an iPhone as a single file.

```text
Build a mobile-first tool as one HTML file. Inline all CSS and JavaScript. Do not use a CDN, web font, icon font, or external image.

Phone constraints:
- viewport width=device-width, initial-scale=1, viewport-fit=cover
- safe-area-inset on the sticky header, footer, and any fixed bottom bar
- minimum 44px tap targets
- 16px text on inputs, selects, and search so iOS does not zoom
- 100dvh page, max-width 720px column, no hover-only information
- color-scheme: light
- system font stack, inline SVG icons
- one primary write action in a bottom sheet; destructive or reload actions use the rose header button

Visual system (trivia shell):
- canvas #f8fafc, cards white, border #e2e8f0, radius 16px, hero radius 24px
- sticky white header at 95% opacity with blur, slim gradient progress bar (amber #fbbf24 → sky #38bdf8 → emerald #10b981)
- logo tile 40px, radius 16px, gradient #fbbf24 to #f97316
- title weight 900, slate-900; secondary text slate-500
- header stat pill: slate-100, sky number, emerald number
- rose action #f43f5e, pressed scale 0.96, soft rose shadow
- sky selected pill #0ea5e9 and sky primary button #0284c7
- hero gradient #4f46e5 → #0284c7 → #14b8a6, soft blur orbs, translucent badge
- horizontal scrolling pills, active pill sky, inactive pill slate-100
- empty state: 64px slate circle, short title, one-line hint
- bottom sheet radius 24px 24px 0 0, grab handle, slate summary box, full-width primary
- selection highlight #fde68a

Information architecture:
- sticky header: identity, live counts, one reload action, one server/settings action
- status line under the header, role=status, rose error treatment
- optional connect card when the API origin is not this page: URL field, save, remember in localStorage, same-origin shortcut
- gradient hero for the current context and the main navigation
- one filter card: search plus pills
- a dense overview (map, strip, or counters) and a vertical card list for the real taps
- fixed bottom bar only while a multi-select mode is on
- one bottom sheet for the write

Behavior rules:
- keep domain logic in one state object
- escape or build DOM nodes for any API text
- if the API already exists, call it; do not embed secrets
- same-origin deployment should work with no typed address
- a file opened on a phone should ask for the API origin once
- preserve the desktop product's date math, payloads, and status sentences when porting an existing tool

Product to build:
<replace this block with the screens, data, and API>
```
