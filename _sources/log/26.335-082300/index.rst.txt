:type: log
:date: 26.335-082300
:author: phi

Clerk v0.3.7 — Native GTK Printing in photon-app
================================================

Enabled native GTK3/WebKit2GTK printing and browser navigation shortcuts across standalone ``photon-app`` windows:

- Connected WebKit2 ``print`` signal to ``print_op.run_dialog(win)`` so ``window.print()`` and ``Ctrl+P`` (plus ``Ctrl+Shift+P`` everywhere and ``photonApp`` bridge ``print``) launch the native GTK Print Dialog cleanly.
- Added ``Alt+Left`` / ``Alt+Right`` history navigation, ``F5`` reload, and ``Ctrl+=`` / ``Ctrl+-`` / ``Ctrl+0`` zoom controls for chromeless app windows.
