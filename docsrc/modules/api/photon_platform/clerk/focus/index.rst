photon_platform.clerk.focus
===========================

.. py:module:: photon_platform.clerk.focus

.. autoapi-nested-parse::

   Named Human-AI focus bridge persisted atomically in ``~/.local/state/clerk/focus.json``.



Attributes
----------

.. autoapisummary::

   photon_platform.clerk.focus.DEFAULT_SLOT


Classes
-------

.. autoapisummary::

   photon_platform.clerk.focus.FocusSlot


Functions
---------

.. autoapisummary::

   photon_platform.clerk.focus.default_focus_path
   photon_platform.clerk.focus.set_focus
   photon_platform.clerk.focus.get_focus
   photon_platform.clerk.focus.list_focus_slots
   photon_platform.clerk.focus.clear_focus


Module Contents
---------------

.. py:data:: DEFAULT_SLOT
   :value: 'default'


.. py:function:: default_focus_path(config: photon_platform.clerk.config.ClerkConfig | None = None) -> pathlib.Path

   Return the canonical Clerk focus JSON path.


.. py:class:: FocusSlot

   One pinned Human-AI focus slot inside ``focus.json``.


   .. py:attribute:: slot
      :type:  str


   .. py:attribute:: path
      :type:  str | None


   .. py:attribute:: selected_paths
      :type:  tuple[str, ...]
      :value: ()



   .. py:attribute:: note
      :type:  str | None
      :value: None



   .. py:attribute:: source
      :type:  str
      :value: 'cli'



   .. py:attribute:: updated_at
      :type:  str
      :value: ''



   .. py:attribute:: context
      :type:  dict[str, Any] | None
      :value: None



   .. py:method:: to_dict() -> dict[str, Any]

      Serialize slot to a JSON-friendly dictionary.



.. py:function:: set_focus(path: pathlib.Path | str | None = None, *, selected_paths: collections.abc.Sequence[pathlib.Path | str] = (), note: str | None = None, slot: str = DEFAULT_SLOT, source: str = 'cli', focus_file: pathlib.Path | None = None, include_context: bool = True) -> FocusSlot

   Pin a directory/file and optional selection into a named Clerk focus slot.

   :param path: Primary focused directory or file path. Defaults to the first
                selected path when omitted.
   :param selected_paths: Optional ordered list of marked files/items.
   :param note: Optional human or agent handoff note.
   :param slot: Named focus slot (defaults to ``"default"``).
   :param source: Origin surface (``"cli"``, ``"svxiv"``, ``"ui"``, ``"mcp"``).
   :param focus_file: Optional override destination path.
   :param include_context: Attach resolved :func:`determine_context` metadata when true.

   :returns: The persisted :class:`FocusSlot`.


.. py:function:: get_focus(slot: str = DEFAULT_SLOT, *, focus_file: pathlib.Path | None = None) -> FocusSlot | None

   Read a named focus slot from ``focus.json``.

   :param slot: Focus slot name (defaults to ``"default"``).
   :param focus_file: Optional override focus file path.

   :returns: :class:`FocusSlot` if populated, or ``None``.


.. py:function:: list_focus_slots(*, focus_file: pathlib.Path | None = None) -> dict[str, FocusSlot]

   Return all currently populated focus slots keyed by slot name.


.. py:function:: clear_focus(slot: str | None = DEFAULT_SLOT, *, focus_file: pathlib.Path | None = None) -> bool

   Clear a single named slot, or all slots when ``slot`` is ``None``.

   :param slot: Slot name to remove, or ``None`` to clear all slots.
   :param focus_file: Optional override focus file path.

   :returns: ``True`` if anything was removed, ``False`` otherwise.


