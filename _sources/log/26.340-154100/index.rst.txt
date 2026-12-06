:type: log
:date: 26.340-154100
:author: phi

Clerk v0.7.0 — Situational Awareness (SA) Annunciator Cockpit & Fleet LED Rack
==============================================================================

Decluttered the Repo Cockpit, Org dashboards, and Workspace Attention Radar into a tight, zero-redundancy Situational Awareness instrument console inspired by ``~/.photon/.prompt`` and ``~/.photon/tools/git/_main.sh``:

- **Fixed-Slot Capability Annunciator**: Replaced the 16 verbose ``has_*`` pills and 3 dense summary cards with 22 fixed-position inline-SVG annunciator lamps (``CODE``, ``DOCS``, ``VISUAL``, ``CODEX``, ``MEDIA``, ``OPS``) that light up in semantic color when present/healthy, glow amber/red when stale or unbuilt, and stay grayed out when missing so gaps jump off the screen immediately.
- **Prompt-Style Git SA Strip**: Consolidated branch, latest tag, fixed-position lit/dim working-tree & sync counters (``✓ + ! ? $ ↑ ↓``), and latest commit subject into one hairline ``GIT`` instrument row.
- **Aligned Org & Attention SA LED Rack**: Brought the same prompt ``Git SA`` grammar and a vertically aligned 10-LED ``INSTRUMENTS (SA)`` column into Org Table, Org Cards, and Workspace Attention Radar rows.
- **Versioned ES Module Static Prefix**: Added ``/static/v/<version>-<mtime>/`` cache-busting in ``server/app.py`` so WebKit2GTK always resolves all relative ES module imports against a fresh URL prefix after frontend edits.
