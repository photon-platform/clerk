:type: log
:date: 26.339-082500
:author: phi

Clerk v0.4.1 — Audio Playback Control & Chordulator Studio Service
==================================================================

Maintenance and reliability release:

- **Visible ``mpv`` Audio Windows**: Updated all ``mpv`` openers (``config.py``, ``launchers.py``, ``media.py``) to pass ``--force-window=yes --player-operation-mode=pseudo-gui`` so audio files never play invisibly in the background.
- **Embedded Media Lifecycle Cleanup**: Added ``stopEmbeddedMedia()`` in ``clerk.js`` across view switches, directory navigation, Gallery Stage exit, and tab changes, and removed surprise ``autoplay`` on Gallery Stage media.
- **Chordulator Studio Service**: Registered ``chordulator-studio`` (port ``7788``, ``org.photon.ChordulatorStudio``) in Clerk's built-in desktop-web service catalog.
