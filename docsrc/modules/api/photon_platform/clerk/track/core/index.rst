photon_platform.clerk.track.core
================================

.. py:module:: photon_platform.clerk.track.core

.. autoapi-nested-parse::

   Clerk track core logic.



Functions
---------

.. autoapisummary::

   photon_platform.clerk.track.core.get_frontmatter_and_content
   photon_platform.clerk.track.core.get_todos
   photon_platform.clerk.track.core.report_todos_md
   photon_platform.clerk.track.core.report_todos_rich
   photon_platform.clerk.track.core.report_todos_json
   photon_platform.clerk.track.core.report_todos_list
   photon_platform.clerk.track.core.create_todo_file
   photon_platform.clerk.track.core.archive_todo_file


Module Contents
---------------

.. py:function:: get_frontmatter_and_content(file_path: pathlib.Path) -> tuple[dict, str]

   Extract frontmatter and content from a markdown or RST file.

   For MD: Assumes frontmatter is between the first two '---' lines.
   For RST: Assumes field lists at the top (e.g. :order: 1).


.. py:function:: get_todos(base_path: pathlib.Path) -> dict[str, list[dict]]

   Scan for ``docsrc/todos/*.md`` and ``.rst`` files recursively from base_path.

   Returns a dictionary of relative paths to valid todo dictionaries.


.. py:function:: report_todos_md(todos_map: dict[str, list[dict]]) -> None

   Print a formatted markdown report of todos.


.. py:function:: report_todos_rich(todos_map: dict[str, list[dict]], group_by_project: bool = False) -> None

   Print a formatted rich text report of todos.


.. py:function:: report_todos_json(todos_map: dict[str, list[dict]]) -> None

   Print a JSON representation of todos.


.. py:function:: report_todos_list(todos_map: dict[str, list[dict]]) -> None

   Print a simple list of todo titles, sorted globally by order.


.. py:function:: create_todo_file(target_dir: pathlib.Path, title: str, *, order: int = 10, body: str = '', ext: str = 'rst') -> dict

   Create a new ordered todo file under ``docsrc/todos/`` (or ``todos/``).


.. py:function:: archive_todo_file(file_path: pathlib.Path) -> dict

   Move a completed todo file safely into ``.archive/`` beside it.


