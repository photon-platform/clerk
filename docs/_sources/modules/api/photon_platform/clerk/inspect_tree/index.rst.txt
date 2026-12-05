photon_platform.clerk.inspect_tree
==================================

.. py:module:: photon_platform.clerk.inspect_tree

.. autoapi-nested-parse::

   Structured AST & Sphinx/Codex tree analyzers for ``src/`` and ``docsrc/`` navigation.



Functions
---------

.. autoapisummary::

   photon_platform.clerk.inspect_tree.inspect_src_tree
   photon_platform.clerk.inspect_tree.inspect_docsrc_tree
   photon_platform.clerk.inspect_tree.inspect_resources_tree
   photon_platform.clerk.inspect_tree.inspect_repo_subtrees


Module Contents
---------------

.. py:function:: inspect_src_tree(target_path: pathlib.Path | str, *, repo_root: pathlib.Path | None = None, max_modules: int = 350) -> dict[str, Any]

   Analyze a repository's ``src/`` subtree into packages, modules, and global AST symbols.


.. py:function:: inspect_docsrc_tree(target_path: pathlib.Path | str, *, repo_root: pathlib.Path | None = None, max_pages: int = 300) -> dict[str, Any]

   Analyze a ``docsrc/`` subtree into titled sections, pages, reading order, and plates.


.. py:function:: inspect_resources_tree(target_path: pathlib.Path | str, repo_root: pathlib.Path | str | None = None, *, max_folios: int = 800) -> dict[str, Any]

   Analyze a repository's ``resources/`` archival/codex tree (editions, folios, scans, RST, SVGs).


.. py:function:: inspect_repo_subtrees(repo_root: pathlib.Path) -> list[dict[str, Any]]

   Return crisp quick-navigation metadata for key subtrees inside ``repo_root``.


