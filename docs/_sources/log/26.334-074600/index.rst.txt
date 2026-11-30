:type: log
:date: 26.334-074600
:author: phi
:tags: agents, registry, init, hero-cards, clerk

Unified 4-Agent Registry & Hero Book Card Scaffolding (v0.3.5)
==============================================================

.. summary::

   Aligned ``clerk``'s canonical agent registry and context router with the
   consolidated ``publish.md`` subagent and ``publish`` + ``scriptorium-codex``
   skills, upgraded ``clerk init`` codex templates to emit ``.. card:: :layout: hero``
   homepages and full Book Root card metadata, and standardized ``--repo`` /
   ``--directory`` / ``--no-cache`` invocations across ``clerk.md``,
   ``clerk-branch``, and ``clerk-rollup``.

Verification
------------

- All ``pytest`` and ``ruff check`` gates pass.
- ``clerk agents sync --scope all --prune`` and ``clerk agents status`` report
  100% alignment (0 drifted).
