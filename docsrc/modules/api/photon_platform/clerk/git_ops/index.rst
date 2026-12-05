photon_platform.clerk.git_ops
=============================

.. py:module:: photon_platform.clerk.git_ops

.. autoapi-nested-parse::

   Safe, structured Git workbench operations for PHOTON Clerk.



Functions
---------

.. autoapisummary::

   photon_platform.clerk.git_ops.find_git_root
   photon_platform.clerk.git_ops.git_workbench_status
   photon_platform.clerk.git_ops.git_file_diff
   photon_platform.clerk.git_ops.git_commit_diff
   photon_platform.clerk.git_ops.git_stage
   photon_platform.clerk.git_ops.git_unstage
   photon_platform.clerk.git_ops.git_discard
   photon_platform.clerk.git_ops.git_commit
   photon_platform.clerk.git_ops.git_checkout
   photon_platform.clerk.git_ops.git_stash
   photon_platform.clerk.git_ops.git_sync


Module Contents
---------------

.. py:function:: find_git_root(path: pathlib.Path | str) -> pathlib.Path | None

   Resolve the enclosing Git repository root for ``path``, or ``None``.


.. py:function:: git_workbench_status(path: pathlib.Path | str, *, commit_limit: int = 30) -> dict[str, Any]

   Return structured working-tree status, branches, stashes, and recent commits.


.. py:function:: git_file_diff(path: pathlib.Path | str, rel_path: str, *, staged: bool = False) -> dict[str, Any]

   Return unified diff (or new-file preview for untracked files) for ``rel_path``.


.. py:function:: git_commit_diff(path: pathlib.Path | str, commit_hash: str) -> dict[str, Any]

   Return commit metadata, stat summary, and unified patch for ``commit_hash``.


.. py:function:: git_stage(path: pathlib.Path | str, *, paths: list[str] | None = None, all_files: bool = False) -> dict[str, Any]

   Stage specific relative paths or all working-tree changes.


.. py:function:: git_unstage(path: pathlib.Path | str, *, paths: list[str] | None = None, all_files: bool = False) -> dict[str, Any]

   Unstage specific relative paths or all staged changes.


.. py:function:: git_discard(path: pathlib.Path | str, rel_path: str, *, dry_run: bool = False) -> dict[str, Any]

   Discard unstaged working-tree edits on a tracked file (never deletes untracked files).


.. py:function:: git_commit(path: pathlib.Path | str, message: str, *, dry_run: bool = False) -> dict[str, Any]

   Create a commit from currently staged changes.


.. py:function:: git_checkout(path: pathlib.Path | str, branch: str, *, create: bool = False) -> dict[str, Any]

   Switch to an existing branch or create a new branch.


.. py:function:: git_stash(path: pathlib.Path | str, *, action: Literal['push', 'pop'] = 'push', message: str = '') -> dict[str, Any]

   Push working-tree changes onto the stash stack or pop the latest stash.


.. py:function:: git_sync(path: pathlib.Path | str, *, action: Literal['pull', 'push', 'fetch'] = 'pull') -> dict[str, Any]

   Run ``git fetch``, ``git pull --ff-only``, or ``git push``.


