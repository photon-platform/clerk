:type: log
:date: 26.337-134000
:author: phi

Clerk v0.4.0 — Built-In Site Serving, Folio Manager, Ranger Keymap, Gallery Stage & Open With
==============================================================================================

Major ergonomics and workflow release aligning Clerk's desktop-web cockpit with Ranger muscle memory and zero-friction publishing previews:

- **Built-In ``/site/<org>/<repo>/`` Static Serving**: ``clerkd`` now serves every repository's built ``docs/`` (or standalone ``index.html``) directly over HTTP with ``Cache-Control: no-cache``, ``publish.site`` / ``publish.serve`` actions, Repo Cockpit and ``docsrc/`` launchers, and direct **View Built Page** links.
- **Fixed & Managed Folio Review Sessions**: Corrected the ``publish.folio`` capability requirement (``folio_scans``), added persistent process tracking in ``launchers.py`` (reusing live servers and exposing one-click **Stop** controls over SSE), and surfaced **Folio Viewer** buttons across codex views.
- **Ranger-Aligned Keymap & Clamped Lists**: Introduced the ``w*`` leader chord for views and app windows, direct ``W`` / ``V`` repo launchers, strictly clamped list scrolling (no wrap-around), ``gg`` / ``G`` / ``J`` / ``K`` / ``H`` / ``L`` / ``uq`` / ``Tab`` navigation, full 2-key Ranger file chords with a live status-bar prompt, and ``rc.conf``-aligned ``g*`` bookmarks.
- **In-Place Gallery Single-Image Stage & ``r`` Open With Modal**: Pressing ``Enter`` in Gallery now toggles smoothly between the Contact Sheet Grid and a full Single-Image Stage (with SVG themes, facsimile underlays, and zoom), and pressing ``r`` opens a numbered Ranger-style ``Open With…`` picker (including live HTTP HTML serving, ``nvim``, and custom commands).
- **Verification**: Full ``xvfb-run pytest`` suite (**69 passed, 0 skipped**, including headless WebKit2GTK E2E checks for Ranger chords, clamped scrolling, and Gallery stage toggling), ``ruff check``, and ``node --check`` all clean.
