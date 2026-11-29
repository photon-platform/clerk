photon_platform.clerk.viewer.styles
===================================

.. py:module:: photon_platform.clerk.viewer.styles

.. autoapi-nested-parse::

   Custom CSS profile engine, theme tokens, and live stylesheet file watcher.



Attributes
----------

.. autoapisummary::

   photon_platform.clerk.viewer.styles.BASE_SHADOW_CSS
   photon_platform.clerk.viewer.styles.THEME_CSS_MAP
   photon_platform.clerk.viewer.styles.BUNDLED_PUBLISH_CSS
   photon_platform.clerk.viewer.styles.BUNDLED_EXPLORER_CSS
   photon_platform.clerk.viewer.styles.BUNDLED_MEDALLION_CSS


Classes
-------

.. autoapisummary::

   photon_platform.clerk.viewer.styles.StyleEngine


Functions
---------

.. autoapisummary::

   photon_platform.clerk.viewer.styles.extract_css_rules_matching
   photon_platform.clerk.viewer.styles.load_publish_css
   photon_platform.clerk.viewer.styles.load_explorer_css
   photon_platform.clerk.viewer.styles.get_theme_css
   photon_platform.clerk.viewer.styles.css_path_id


Module Contents
---------------

.. py:data:: BASE_SHADOW_CSS
   :type:  str
   :value: Multiline-String

   .. raw:: html

      <details><summary>Show Value</summary>

   .. code-block:: python

      """:host {
        display: flex;
        align-items: center;
        justify-content: center;
        width: 100%;
        height: 100%;
        box-sizing: border-box;
        overflow: visible;
      }
      
      .svxiv-root {
        position: relative;
        display: flex;
        align-items: center;
        justify-content: center;
        width: 100%;
        height: 100%;
        box-sizing: border-box;
      }
      
      .svxiv-root > svg {
        display: block;
        width: 100%;
        height: 100%;
        max-width: none !important;
        max-height: none !important;
        overflow: hidden;
      }
      
      .svxiv-root > svg#drawing,
      .svxiv-root > svg.geometor-svg {
        width: 100% !important;
        height: 100% !important;
        max-height: none !important;
        border: none !important;
        border-radius: 0 !important;
      }
      
      .svxiv-root.svxiv-hide-elements #elements,
      .svxiv-root.svxiv-hide-elements [data-layer="elements"] { display: none !important; }
      .svxiv-root.svxiv-hide-graphics #graphics,
      .svxiv-root.svxiv-hide-graphics [data-layer="graphics"] { display: none !important; }
      .svxiv-root.svxiv-hide-points #points,
      .svxiv-root.svxiv-hide-points [data-layer="points"] { display: none !important; }
      .svxiv-root.svxiv-hide-labels #labels,
      .svxiv-root.svxiv-hide-labels [data-layer="labels"] { display: none !important; }
      .svxiv-root.svxiv-hide-highlights #highlights,
      .svxiv-root.svxiv-hide-highlights [data-layer="highlights"] { display: none !important; }
      .svxiv-root.svxiv-hide-facsimile .facsimile-img { opacity: 0 !important; }
      """

   .. raw:: html

      </details>



.. py:data:: THEME_CSS_MAP
   :type:  dict[str, str]

.. py:data:: BUNDLED_PUBLISH_CSS
   :type:  str
   :value: Multiline-String

   .. raw:: html

      <details><summary>Show Value</summary>

   .. code-block:: python

      """svg.euclid-graphic {
        font-family: var(--geom-font-sans, 'Fira Sans Condensed', 'Fira Sans', sans-serif);
        font-style: normal;
        font-weight: 700;
        background-color: var(--geom-bg, transparent);
      }
      svg.euclid-graphic .geom-line,
      svg.euclid-graphic .line,
      svg.euclid-graphic .element,
      svg.euclid-graphic .graphic-seg,
      svg.euclid-graphic :where(.geom-segment, .struct-segment, .Line, .Segment, .construct, .line-primary) {
        stroke: var(--geom-fg, #d6cfc5);
        stroke-width: 1.8;
        stroke-linecap: round;
        stroke-linejoin: round;
        fill: none;
      }
      svg.euclid-graphic .geom-bold {
        stroke: var(--geom-fg, #d6cfc5);
        stroke-width: 2.2;
        stroke-linecap: round;
        stroke-linejoin: round;
        fill: none;
      }
      svg.euclid-graphic .geom-circle,
      svg.euclid-graphic .geom-curve,
      svg.euclid-graphic .geom-ellipse,
      svg.euclid-graphic :where(.Circle, .Curve, .conic-curve, .conic-locus) {
        stroke: var(--geom-fg, #d6cfc5);
        stroke-width: 1.8;
        stroke-linecap: round;
        stroke-linejoin: round;
        fill: none;
      }
      svg.euclid-graphic .geom-arc {
        stroke: var(--geom-fg, #d6cfc5);
        stroke-width: 1.6;
        stroke-linecap: round;
        fill: none;
      }
      svg.euclid-graphic .geom-dashed,
      svg.euclid-graphic .geom-line-dashed,
      svg.euclid-graphic .geom-arc-dashed,
      svg.euclid-graphic .geom-aux,
      svg.euclid-graphic .geom-Auxiliary,
      svg.euclid-graphic .geom-construction,
      svg.euclid-graphic :where(.aux-line, .aux-segment, .aux-circle, .auxiliary, .extension, .guide, .guide-line, .line-guide) {
        stroke: var(--geom-fg, #d6cfc5);
        stroke-width: 1.5;
        stroke-dasharray: 4, 3;
        stroke-linecap: round;
        stroke-linejoin: round;
        fill: none;
      }
      svg.euclid-graphic :where(.geom-accent-line, .geom-accent, .accent-line, .line-accent, .golden-segment, .golden-seg, .golden-major, .golden-minor, .geom-circle-accent) {
        stroke: var(--geom-accent, #e8b85a);
        stroke-width: 2.2;
        stroke-linecap: round;
        stroke-linejoin: round;
        fill: none;
      }
      svg.euclid-graphic :where(.geom-assert-line, .geom-assert, .line-result, .geom-circle-assert) {
        stroke: var(--geom-assert, #5ec27e);
        stroke-width: 2.1;
        stroke-linecap: round;
        stroke-linejoin: round;
        fill: none;
      }
      svg.euclid-graphic :where(.geom-hyper-line, .geom-hyper, .geom-circle-hyper) {
        stroke: var(--geom-hyper, #60a5fa);
        stroke-width: 2.1;
        stroke-linecap: round;
        stroke-linejoin: round;
        fill: none;
      }
      svg.euclid-graphic :where(.geom-rose-line, .geom-rose, .geom-circle-rose) {
        stroke: var(--geom-rose, #fb7185);
        stroke-width: 2.0;
        stroke-linecap: round;
        stroke-linejoin: round;
        fill: none;
      }
      svg.euclid-graphic .geom-polygon,
      svg.euclid-graphic .poly,
      svg.euclid-graphic .graphic-poly,
      svg.euclid-graphic :where(.Polygon) {
        fill: var(--geom-poly-fill, #d6cfc5);
        fill-opacity: 0.04;
        stroke: none;
      }
      svg.euclid-graphic .geom-polygon-bordered,
      svg.euclid-graphic .geom-polygon-stroked,
      svg.euclid-graphic .geom-space {
        fill: var(--geom-poly-fill, #d6cfc5);
        fill-opacity: 0.04;
        stroke: var(--geom-fg, #d6cfc5);
        stroke-width: 1.8;
        stroke-linecap: round;
        stroke-linejoin: round;
      }
      svg.euclid-graphic .geom-point,
      svg.euclid-graphic .point,
      svg.euclid-graphic :where(.Point, .pt, .pt-given) {
        fill: var(--geom-fg, #d6cfc5);
        stroke: var(--geom-point-stroke, #1e1e20);
        stroke-width: 1;
      }
      svg.euclid-graphic .geom-label,
      svg.euclid-graphic .label,
      svg.euclid-graphic .lbl {
        font-family: var(--geom-font-sans, 'Fira Sans Condensed', 'Fira Sans', sans-serif);
        font-size: 14.5px;
        font-weight: 700;
        font-style: normal;
        fill: var(--geom-fg, #d6cfc5);
        stroke: none;
        user-select: none;
      }
      svg.euclid-graphic .geom-overlay,
      svg.euclid-graphic #highlights > * {
        opacity: 0;
        pointer-events: none;
      }
      svg.euclid-graphic [data-ref]:hover,
      svg.euclid-graphic .highlight,
      svg.euclid-graphic .geom-highlight-active {
        opacity: 1 !important;
        stroke: var(--geom-accent, #e8b85a) !important;
        stroke-opacity: 1 !important;
        cursor: pointer;
      }
      svg.euclid-graphic circle.geom-point:hover,
      svg.euclid-graphic #points circle:hover {
        opacity: 1 !important;
        fill: var(--geom-accent, #e8b85a) !important;
        stroke: none !important;
      }
      svg.euclid-graphic text:hover {
        opacity: 1 !important;
        fill: var(--geom-accent, #e8b85a) !important;
        stroke: none !important;
      }
      svg.euclid-graphic[data-graphic-id="0003.g1"] {
        --geom-fg: #000000;
        --geom-point-stroke: #ffffff;
      }
      svg.euclid-graphic[data-graphic-id="0003.g1"] .geom-line,
      svg.euclid-graphic[data-graphic-id="0003.g1"] .geom-circle {
        opacity: 0.25;
      }
      svg.euclid-graphic[data-graphic-id="0003.g1"] .geom-point {
        opacity: 0.35;
      }
      svg.euclid-graphic[data-graphic-id="0003.g1"] .geom-label {
        opacity: 0;
      }
      """

   .. raw:: html

      </details>



.. py:data:: BUNDLED_EXPLORER_CSS
   :type:  str
   :value: Multiline-String

   .. raw:: html

      <details><summary>Show Value</summary>

   .. code-block:: python

      """#drawing {
        width: 100%;
        height: 100%;
        cursor: default;
        background-color: var(--accent-color, #161616);
      }
      #points circle {
        fill: var(--text-color, #e0e0e0);
        stroke: var(--background-color, #121212);
        stroke-width: 3;
        vector-effect: non-scaling-stroke;
      }
      #points circle.given { fill: #6F6; }
      #points circle.guide { fill: orange; stroke-dasharray: none; }
      #points circle.selected, #points circle.target {
        stroke: var(--select-color, #0ff);
        fill: gold;
      }
      #elements line {
        fill: none;
        stroke: #999;
        stroke-width: 2;
        vector-effect: non-scaling-stroke;
      }
      #elements circle {
        fill: none;
        stroke: #C09;
        stroke-width: 2;
        vector-effect: non-scaling-stroke;
      }
      #elements line.golden, #elements circle.golden { stroke: gold; }
      #elements .bisector { stroke-dasharray: 8, 4, 2, 4; }
      #elements .guide { stroke: orange; stroke-dasharray: 2, 4; }
      #graphics polyline {
        stroke: #36c9;
        fill: none;
        stroke-width: 8;
        vector-effect: non-scaling-stroke;
      }
      #graphics polygon {
        stroke: #36c9;
        fill: #36c3;
        stroke-width: 8;
        vector-effect: non-scaling-stroke;
      }
      .light-theme #points circle { fill: var(--text-color, #000); stroke: var(--background-color, #fff); }
      .light-theme #points circle.given { fill: #090; }
      .light-theme #elements line { stroke: #666; }
      .light-theme #elements circle { stroke: #f0c; }
      .light-theme #elements line.golden, .light-theme #elements circle.golden { stroke: #cc6; }
      .light-theme #graphics polyline { stroke: #36c; }
      .light-theme #graphics polygon { stroke: #36c; fill: #36c3; }
      """

   .. raw:: html

      </details>



.. py:data:: BUNDLED_MEDALLION_CSS
   :type:  str
   :value: Multiline-String

   .. raw:: html

      <details><summary>Show Value</summary>

   .. code-block:: python

      """.svxiv-root[data-theme="dark"] .medallion-coin,
      .svxiv-root[data-theme="checker"] .medallion-coin {
        --med-bg: #0d1017;
        --med-fg: #eef2f7;
        --med-det: #8e9db2;
        --med-scaf: #46566c;
        --med-gold: #d4af37;
      }
      .svxiv-root[data-theme="light"] .medallion-coin {
        --med-bg: #f8f5ee;
        --med-fg: #181c24;
        --med-det: #556173;
        --med-scaf: #9da8b8;
        --med-gold: #b07f10;
      }
      .svxiv-root[data-theme="parchment"] .medallion-coin {
        --med-bg: #f3ede0;
        --med-fg: #1f1b16;
        --med-det: #5c5346;
        --med-scaf: #a29785;
        --med-gold: #a87612;
      }
      .svxiv-root[data-theme="print"] .medallion-coin {
        --med-bg: #ffffff;
        --med-fg: #000000;
        --med-det: #3f3f46;
        --med-scaf: #71717a;
        --med-gold: #9a6b0c;
      }
      """

   .. raw:: html

      </details>



.. py:function:: extract_css_rules_matching(css_text: str, needle: str) -> str

   Extract top-level CSS rules whose selector block contains ``needle``.

   Uses a brace-balanced scanner so multiline selectors, CSS comments, quoted
   strings, and ``:where(...)`` blocks are parsed cleanly without regex pitfalls.

   :param css_text: Full CSS stylesheet text.
   :param needle: Substring that must appear in the rule's selector header.

   :returns: Concatenated matching CSS rules.


.. py:function:: load_publish_css() -> str

   Load the ``svg.euclid-graphic`` stylesheet slice from ``photon-platform/publish``.

   Falls back to :data:`BUNDLED_PUBLISH_CSS` when ``publish`` is unavailable.


.. py:function:: load_explorer_css() -> str

   Load canonical ``geometor-svg.css`` from ``geometor/explorer``, with legacy & bundled fallback.


.. py:function:: get_theme_css(theme: str) -> str

   Return CSS custom property declarations for the given viewer theme.


.. py:function:: css_path_id(path: pathlib.Path) -> str

   Compute a stable short identifier for a repo-local CSS path.


.. py:class:: StyleEngine(user_css_files: collections.abc.Sequence[pathlib.Path] = ())

   Resolves, caches, and watches ecosystem, repo, and user CSS stylesheets.


   .. py:attribute:: user_css_files
      :type:  list[pathlib.Path]


   .. py:method:: register_repo_css(path: pathlib.Path | None) -> str | None

      Register a discovered repo-local ``custom.css`` and return its ID.



   .. py:method:: get_profile_css(profile: str) -> str

      Return cached CSS text for a profile (``publish``, ``explorer``, ``medallion``, ``raw``).



   .. py:method:: get_user_css() -> str

      Read and concatenate all configured ``--css`` user stylesheets.



   .. py:method:: get_repo_css(css_id: str) -> str

      Read a registered repo-local ``custom.css`` by its short ID.



   .. py:method:: clear_profile_cache() -> None

      Invalidate cached ecosystem profile CSS so reload picks up disk edits.



   .. py:method:: check_updates() -> dict[str, str]

      Poll watched user and repo CSS files for modifications on disk.

      :returns: Mapping of changed channel keys (``"user"`` or ``"repo:<id>"``) to
                freshly loaded CSS strings. Empty dict when nothing changed.



