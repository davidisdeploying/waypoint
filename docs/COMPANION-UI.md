# Waypoint Companion private workspace

`/v2/companion` is the private setup, slide-review and recorded-visit page for the Chrome desktop extension. Contents, the Cloud library/settings and shell utility navigation link to it. It does not start capture, create timer events, change a grade, mark a lesson complete or publish media merely by opening it.

## Setup and connection

The download uses the fixed private same-origin `/api/v2/study/companion/extension.zip` endpoint. Unzip the package, enable Chrome Developer mode, load the extension directory containing `manifest.json`, and pin it. Keep Waypoint signed in in that Chrome profile; choose Connect Waypoint in the extension, then invoke it on the Skill Builder tab to enable capture. The extension owns the actual connection, permission, capture and upload controls. Chrome on iPhone cannot run this desktop package.

The page can display a bounded `waypoint-companion:status` window event from the extension's own bridge and a `data-waypoint-companion-version` presence marker. This is a display-only convenience, not an authentication or authorization decision. It never triggers authenticated fetches or sends commands to the extension. Version and queue counters are validated; the page does not receive IDs, epochs or credentials through this display channel. No privileged page-to-extension proxy is exposed.

## Private capture review

The page reads `companion?capture_status=pending|kept|dismissed|all` through the ordinary epoch-bound `studyGet` interface. Each filter is fetched server-side so older pending candidates remain reachable independently of the recent kept/dismissed collections. The server returns at most 100 matching recent captures per view; this count is labeled as a recent view rather than the entire stored library.

Image and enlargement paths are constructed from a validated UUID/hex capture identity under `/api/v2/study/companion/captures/{id}/image`. The page never loads an arbitrary image URL supplied in metadata. Captured lesson titles are rendered as text, timestamps display Central Time, and unavailable video positions remain explicitly unavailable.

Keep or Dismiss is an explicit POST to `companion/captures/{id}/review` with `status` and `expected_revision`, using normal CSRF/epoch machinery. The collection refetches after success. Review conflicts remain visible, keeping the old capture available. Dismissal does not delete original media, and Keep means retained privately; neither action publishes the slide to Edgar's Journey. Pending, kept and dismissed views remain separately accessible.

## Visit display and privacy

Recorded source visits display their own Central start/end range, lesson title, active duration and playback/reading breakdown. Inferred reading focus is labeled. Playback, reading and total study intervals may overlap; aggregate accounting belongs to the canonical backend, not a sum of independently displayed counters. These values describe recorded activity, not attention, mastery or exam readiness.

The public Journey is a separate read-only projection. This page, source image endpoints, pending media and detailed source metadata must stay inaccessible on the public hostname. Private routing and download are verified at the gateway/backend in addition to these client-side controls.

The page uses Field Guide typography and existing glass surfaces, keyboard-operable buttons, explicit states and fluid layouts at 320/390px. No required written notes, exercises, autoplay or paid inference are added. SW17 retires the previous shell. Source tests cover setup/no writes, source counts and safe image paths, revisioned keep/dismiss, separate visit time, API/conflict errors, malformed identity rejection, bounded bridge display and active-duration formatting.
