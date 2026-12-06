/** Crisp inline-SVG file-type icon registry and visual file classifier. */

import { basename } from "./state.js";

// ---- Crisp Inline-SVG File Type Icons & Semantic Colors ----
export const FILE_ICON_SVGS = {
  dir: '<svg class="ft-svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linejoin="round"><path d="M1.8 4.2c0-.7.5-1.2 1.2-1.2h3.1l1.4 1.5H13c.7 0 1.2.5 1.2 1.2v6.6c0 .7-.5 1.2-1.2 1.2H3c-.7 0-1.2-.5-1.2-1.2V4.2z" fill="currentColor" fill-opacity="0.16"/></svg>',
  gitDir: '<svg class="ft-svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.35" stroke-linejoin="round"><path d="M1.8 4.2c0-.7.5-1.2 1.2-1.2h3.1l1.4 1.5H13c.7 0 1.2.5 1.2 1.2v6.6c0 .7-.5 1.2-1.2 1.2H3c-.7 0-1.2-.5-1.2-1.2V4.2z" fill="currentColor" fill-opacity="0.18"/><path d="M8 6.8l2 2-2 2-2-2 2-2z" fill="currentColor" stroke="none"/></svg>',
  python: '<svg class="ft-svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.35" stroke-linecap="round" stroke-linejoin="round"><path d="M5.2 6.8V4.2c0-1 .9-1.7 2.8-1.7s2.8.7 2.8 1.7v2.4c0 .9-.7 1.4-1.6 1.4H6.8c-.9 0-1.6.5-1.6 1.4v2.4c0 1 .9 1.7 2.8 1.7s2.8-.7 2.8-1.7V9.2"/><circle cx="7" cy="4.4" r="0.7" fill="currentColor" stroke="none"/><circle cx="9" cy="11.6" r="0.7" fill="currentColor" stroke="none"/></svg>',
  rust: '<svg class="ft-svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.35"><circle cx="8" cy="8" r="3.4"/><path d="M8 2.2v1.6M8 12.2v1.6M2.2 8h1.6M12.2 8h1.6M3.9 3.9l1.1 1.1M11 11l1.1 1.1M12.1 3.9L11 5M5 11l-1.1 1.1" stroke-linecap="round"/></svg>',
  js: '<svg class="ft-svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round"><rect x="2.2" y="2.2" width="11.6" height="11.6" rx="2" fill="currentColor" fill-opacity="0.14"/><path d="M6.6 5.6v4.1c0 .8-.5 1.3-1.3 1.3-.4 0-.7-.1-.9-.3M11.4 6.5c-.3-.5-.8-.8-1.5-.8-.8 0-1.3.4-1.3 1 0 .6.4.9 1.3 1.1l.4.1c.8.2 1.2.6 1.2 1.2 0 .8-.7 1.3-1.6 1.3-.8 0-1.4-.3-1.7-.9"/></svg>',
  ts: '<svg class="ft-svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round"><rect x="2.2" y="2.2" width="11.6" height="11.6" rx="2" fill="currentColor" fill-opacity="0.14"/><path d="M4.4 5.8h3.4M6.1 5.8v4.8M11.6 6.6c-.3-.5-.8-.8-1.4-.8-.7 0-1.2.4-1.2 1 0 .6.4.9 1.2 1.1l.4.1c.7.2 1.1.5 1.1 1.1 0 .8-.6 1.3-1.5 1.3-.7 0-1.3-.3-1.6-.8"/></svg>',
  html: '<svg class="ft-svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.45" stroke-linecap="round" stroke-linejoin="round"><path d="M5.5 4.4L2.2 8l3.3 3.6M10.5 4.4L13.8 8l-3.3 3.6M8.9 3.6L7.1 12.4"/></svg>',
  css: '<svg class="ft-svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.45" stroke-linecap="round"><path d="M6.2 2.8L4.8 13.2M11.2 2.8L9.8 13.2M3 5.8h10.4M2.6 10.2H13"/></svg>',
  shell: '<svg class="ft-svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round"><rect x="2" y="2.6" width="12" height="10.8" rx="1.8" fill="currentColor" fill-opacity="0.12"/><path d="M4.8 6.2L7.2 8 4.8 9.8M8.4 10.2h2.8"/></svg>',
  codex: '<svg class="ft-svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.35" stroke-linecap="round" stroke-linejoin="round"><path d="M8 4.2C6.7 3.3 4.6 3 2.5 3.3v8.8c2.1-.3 4.2 0 5.5.9 1.3-.9 3.4-1.2 5.5-.9V3.3c-2.1-.3-4.2 0-5.5.9z" fill="currentColor" fill-opacity="0.15"/><path d="M8 4.2v8.8"/></svg>',
  rst: '<svg class="ft-svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.35" stroke-linecap="round" stroke-linejoin="round"><path d="M3.4 2.2h6.2l3 3v8.6H3.4V2.2z" fill="currentColor" fill-opacity="0.12"/><path d="M9.6 2.2v3h3M5.4 7.6h5.2M5.4 9.8h5.2M5.4 12h3.4"/></svg>',
  markdown: '<svg class="ft-svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.35" stroke-linecap="round" stroke-linejoin="round"><rect x="1.8" y="3.2" width="12.4" height="9.6" rx="1.6" fill="currentColor" fill-opacity="0.12"/><path d="M3.8 10.2V5.8l2 2.3 2-2.3v4.4M11.2 5.8v4.2M9.8 8.6l1.4 1.6 1.4-1.6"/></svg>',
  pdf: '<svg class="ft-svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.35" stroke-linecap="round" stroke-linejoin="round"><path d="M3.4 2.2h6.2l3 3v8.6H3.4V2.2z" fill="currentColor" fill-opacity="0.16"/><path d="M9.6 2.2v3h3"/><path d="M5.4 10.6c1.4-2.6 2.6-3.8 3.6-1.2.7 1.7-2.6 1.8-3.6 1.2z"/></svg>',
  tex: '<svg class="ft-svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round"><path d="M12.2 3.2H4.2l4.4 4.8-4.4 4.8h8"/></svg>',
  svg: '<svg class="ft-svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.35" stroke-linejoin="round"><path d="M8 2l5.6 6L8 14 2.4 8 8 2z" fill="currentColor" fill-opacity="0.16"/><circle cx="8" cy="8" r="1.8" fill="currentColor" stroke="none"/></svg>',
  medallion: '<svg class="ft-svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.35"><circle cx="8" cy="8" r="5.6" fill="currentColor" fill-opacity="0.16"/><circle cx="8" cy="8" r="2.6"/><circle cx="8" cy="8" r="0.8" fill="currentColor" stroke="none"/></svg>',
  image: '<svg class="ft-svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.35" stroke-linecap="round" stroke-linejoin="round"><rect x="2.2" y="2.6" width="11.6" height="10.8" rx="1.6" fill="currentColor" fill-opacity="0.14"/><circle cx="5.7" cy="6.1" r="1.1" fill="currentColor" stroke="none"/><path d="M2.6 11.4l3.3-3.1 2.4 2.2 1.8-1.6 3.3 2.5"/></svg>',
  video: '<svg class="ft-svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.35" stroke-linejoin="round"><rect x="2" y="3" width="12" height="10" rx="1.8" fill="currentColor" fill-opacity="0.14"/><path d="M6.6 5.8l4 2.2-4 2.2V5.8z" fill="currentColor" stroke="none"/></svg>',
  audio: '<svg class="ft-svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round"><path d="M6.4 11.4V4.2l6.4-1.4v7.2"/><circle cx="4.8" cy="11.6" r="1.6" fill="currentColor" fill-opacity="0.25"/><circle cx="11.2" cy="10.2" r="1.6" fill="currentColor" fill-opacity="0.25"/></svg>',
  studio: '<svg class="ft-svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.35" stroke-linecap="round" stroke-linejoin="round"><rect x="2.2" y="5.6" width="11.6" height="7.6" rx="1.4" fill="currentColor" fill-opacity="0.14"/><path d="M2.4 5.6l1.8-2.6h9.4l-1.8 2.6M6 3l-1.4 2.6M9.6 3L8.2 5.6"/></svg>',
  cad: '<svg class="ft-svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.35" stroke-linejoin="round"><path d="M8 2.2l5 2.9v5.8L8 13.8l-5-2.9V5.1L8 2.2z" fill="currentColor" fill-opacity="0.14"/><path d="M8 8l5-2.9M8 8L3 5.1M8 8v5.8"/></svg>',
  json: '<svg class="ft-svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.45" stroke-linecap="round" stroke-linejoin="round"><path d="M5.8 3.2c-1.1 0-1.6.6-1.6 1.6v1.6c0 .8-.5 1.4-1.2 1.6.7.2 1.2.8 1.2 1.6v1.6c0 1 .5 1.6 1.6 1.6M10.2 3.2c1.1 0 1.6.6 1.6 1.6v1.6c0 .8.5 1.4 1.2 1.6-.7.2-1.2.8-1.2 1.6v1.6c0 1-.5 1.6-1.6 1.6"/></svg>',
  config: '<svg class="ft-svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round"><path d="M2.6 4.4h10.8M2.6 8h10.8M2.6 11.6h10.8"/><circle cx="5.6" cy="4.4" r="1.4" fill="var(--ui-bg)"/><circle cx="10.4" cy="8" r="1.4" fill="var(--ui-bg)"/><circle cx="6.8" cy="11.6" r="1.4" fill="var(--ui-bg)"/></svg>',
  data: '<svg class="ft-svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.35" stroke-linejoin="round"><rect x="2.2" y="2.8" width="11.6" height="10.4" rx="1.4" fill="currentColor" fill-opacity="0.12"/><path d="M2.2 6.2h11.6M2.2 9.6h11.6M6.4 6.2v7"/></svg>',
  archive: '<svg class="ft-svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.35" stroke-linecap="round" stroke-linejoin="round"><rect x="2.4" y="3" width="11.2" height="10.2" rx="1.4" fill="currentColor" fill-opacity="0.14"/><path d="M2.4 6.2h11.2M6.4 9h3.2"/></svg>',
  lock: '<svg class="ft-svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.35" stroke-linecap="round" stroke-linejoin="round"><rect x="3.4" y="7.2" width="9.2" height="6.2" rx="1.3" fill="currentColor" fill-opacity="0.14"/><path d="M5.4 7.2V5.4a2.6 2.6 0 0 1 5.2 0v1.8"/></svg>',
  text: '<svg class="ft-svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.35" stroke-linecap="round" stroke-linejoin="round"><path d="M3.4 2.2h6.2l3 3v8.6H3.4V2.2z" fill="currentColor" fill-opacity="0.10"/><path d="M9.6 2.2v3h3M5.4 7.8h5.2M5.4 10.4h3.8"/></svg>',
  other: '<svg class="ft-svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.35" stroke-linejoin="round"><path d="M3.6 2.2h5.8l3 3v8.6H3.6V2.2z" fill="currentColor" fill-opacity="0.08"/><path d="M9.4 2.2v3h3"/></svg>',
};

export function classifyFileVisual(entry) {
  if (!entry) return { icon: "other", cls: "ft-other", isDot: false };
  const name = entry.name || basename(entry.path || "");
  const lower = name.toLowerCase();
  const isDot = lower.startsWith(".");
  if (entry.is_dir || entry.kind === "directory" || entry.file_kind === "dir") {
    return entry.has_git
      ? { icon: "gitDir", cls: "ft-git-dir", isDot }
      : { icon: "dir", cls: "ft-dir", isDot };
  }

  const dotIdx = lower.lastIndexOf(".");
  const ext = dotIdx > 0 ? lower.slice(dotIdx) : "";
  const fk = entry.file_kind || "";

  if (fk === "medallion_svg" || lower === "medallion.svg") return { icon: "medallion", cls: "ft-svg", isDot };
  if (fk === "folio_svg" || fk === "media_svg" || ext === ".svg" || ext === ".svgz") return { icon: "svg", cls: "ft-svg", isDot };
  if (fk === "folio_scan" || fk === "media_image" || [".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp", ".avif", ".tif", ".tiff", ".ico"].includes(ext)) {
    return { icon: "image", cls: "ft-image", isDot };
  }
  if (fk === "media_video" || [".mp4", ".mkv", ".mov", ".webm", ".avi"].includes(ext)) return { icon: "video", cls: "ft-video", isDot };
  if (fk === "media_audio" || fk === "music_manifest" || [".wav", ".flac", ".ogg", ".mp3", ".m4a", ".opus", ".csml", ".mid", ".sf2", ".aup4"].includes(ext)) {
    return { icon: "audio", cls: "ft-audio", isDot };
  }
  if (fk === "studio_script" || ext === ".scr") return { icon: "studio", cls: "ft-studio", isDot };
  if (fk === "cad_model" || [".fcstd", ".fcbak", ".fcmat", ".step", ".stp", ".stl", ".obj"].includes(ext)) {
    return { icon: "cad", cls: "ft-cad", isDot };
  }
  if (fk === "python" || ext === ".py" || ext === ".pyi") return { icon: "python", cls: "ft-python", isDot };
  if (fk === "rust" || ext === ".rs") return { icon: "rust", cls: "ft-rust", isDot };
  if ([".js", ".mjs", ".cjs", ".jsx"].includes(ext)) return { icon: "js", cls: "ft-js", isDot };
  if ([".ts", ".tsx"].includes(ext)) return { icon: "ts", cls: "ft-ts", isDot };
  if ([".html", ".htm", ".j2", ".jinja", ".jinja2", ".xml"].includes(ext)) return { icon: "html", cls: "ft-html", isDot };
  if ([".css", ".scss", ".sass", ".less"].includes(ext)) return { icon: "css", cls: "ft-css", isDot };
  if ([".sh", ".bash", ".zsh", ".fish"].includes(ext) || ["makefile", "gnumakefile", "dockerfile", "containerfile", "justfile", ".bashrc", ".zshrc", ".profile", ".functions", ".aliases", ".exports"].includes(lower)) {
    return { icon: "shell", cls: "ft-shell", isDot };
  }
  if (fk === "rst_codex") return { icon: "codex", cls: "ft-codex", isDot };
  if (fk === "rst_doc" || ext === ".rst") return { icon: "rst", cls: "ft-rst", isDot };
  if (fk === "markdown" || ext === ".md" || ext === ".markdown") return { icon: "markdown", cls: "ft-markdown", isDot };
  if (fk === "pdf" || ext === ".pdf") return { icon: "pdf", cls: "ft-pdf", isDot };
  if (ext === ".tex" || ext === ".bib") return { icon: "tex", cls: "ft-tex", isDot };
  if (ext === ".json" || ext === ".jsonl") return { icon: "json", cls: "ft-json", isDot };
  if ([".toml", ".yaml", ".yml", ".ini", ".cfg", ".conf", ".service", ".timer", ".socket", ".desktop", ".env"].includes(ext) || lower === ".env" || lower.endsWith(".conf")) {
    return { icon: "config", cls: "ft-config", isDot };
  }
  if ([".csv", ".tsv", ".sql", ".db", ".sqlite", ".sqlite3"].includes(ext)) return { icon: "data", cls: "ft-data", isDot };
  if ([".zip", ".tar", ".gz", ".bz2", ".xz", ".7z", ".epub", ".whl"].includes(ext)) return { icon: "archive", cls: "ft-archive", isDot };
  if (ext === ".lock" || [".gitignore", ".gitattributes", ".gitmodules", ".editorconfig"].includes(lower)) {
    return { icon: "lock", cls: "ft-lock", isDot };
  }
  if ([".txt", ".log", ".diff", ".patch"].includes(ext) || ["license", "copying", "readme"].includes(lower)) {
    return { icon: "text", cls: "ft-text", isDot };
  }
  return { icon: "other", cls: "ft-other", isDot };
}

export function fileIcon(entry) {
  const vis = classifyFileVisual(entry);
  return `<span class="row-icon ${vis.cls}" aria-hidden="true">${FILE_ICON_SVGS[vis.icon] || FILE_ICON_SVGS.other}</span>`;
}

export function fileNameClass(entry) {
  const vis = classifyFileVisual(entry);
  const parts = ["row-name", vis.cls];
  if (entry.is_dir) parts.push("is-dir");
  if (entry.has_git) parts.push("is-git");
  if (entry.is_symlink) parts.push("is-symlink");
  if (vis.isDot) parts.push("is-dotfile");
  return parts.join(" ");
}

// ---- Crisp 12–14px Situational Awareness (SA) Annunciator Glyphs ----
export const SA_ICON_SVGS = {
  branch: '<svg class="sa-svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"><circle cx="4.5" cy="3.5" r="1.7"/><circle cx="4.5" cy="12.5" r="1.7"/><circle cx="11.5" cy="5.5" r="1.7"/><path d="M4.5 5.2v5.6M11.5 7.2c0 2.4-2.2 3.2-7 3.2"/></svg>',
  tag: '<svg class="sa-svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.45" stroke-linejoin="round"><path d="M2.4 7.8V3.2c0-.4.4-.8.8-.8h4.6l5.8 5.8-5.4 5.4-5.8-5.8z" fill="currentColor" fill-opacity="0.14"/><circle cx="5.4" cy="5.4" r="1" fill="currentColor" stroke="none"/></svg>',
  pkg: '<svg class="sa-svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.45" stroke-linecap="round" stroke-linejoin="round"><path d="M5.2 6.8V4.2c0-1 .9-1.7 2.8-1.7s2.8.7 2.8 1.7v2.4c0 .9-.7 1.4-1.6 1.4H6.8c-.9 0-1.6.5-1.6 1.4v2.4c0 1 .9 1.7 2.8 1.7s2.8-.7 2.8-1.7V9.2"/><circle cx="7" cy="4.4" r="0.7" fill="currentColor" stroke="none"/><circle cx="9" cy="11.6" r="0.7" fill="currentColor" stroke="none"/></svg>',
  tests: '<svg class="sa-svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"><rect x="2.2" y="2.2" width="11.6" height="11.6" rx="2.2" fill="currentColor" fill-opacity="0.12"/><path d="M5.1 8.2l2 2 3.8-4.2"/></svg>',
  rst: '<svg class="sa-svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round"><path d="M3.4 2.2h6.2l3 3v8.6H3.4V2.2z" fill="currentColor" fill-opacity="0.12"/><path d="M9.6 2.2v3h3M5.4 7.8h5.2M5.4 10.4h3.8"/></svg>',
  site: '<svg class="sa-svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.4"><circle cx="8" cy="8" r="5.6" fill="currentColor" fill-opacity="0.12"/><ellipse cx="8" cy="8" rx="2.6" ry="5.6"/><path d="M2.6 8h10.8"/></svg>',
  log: '<svg class="sa-svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="2.4" width="10" height="11.2" rx="1.5" fill="currentColor" fill-opacity="0.12"/><path d="M5.8 5.6h4.4M5.8 8.2h4.4M5.8 10.8h2.8"/></svg>',
  todo: '<svg class="sa-svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.45" stroke-linecap="round" stroke-linejoin="round"><path d="M2.5 4.4l1.2 1.2 2.2-2.2M7.6 4.4h5.8M2.5 8.4l1.2 1.2 2.2-2.2M7.6 8.4h5.8M3 12.2h1.6M7.6 12.2h5.8"/></svg>',
  med: '<svg class="sa-svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.4"><circle cx="8" cy="8" r="5.6" fill="currentColor" fill-opacity="0.14"/><circle cx="8" cy="8" r="2.5"/><circle cx="8" cy="8" r="0.8" fill="currentColor" stroke="none"/></svg>',
  bnr: '<svg class="sa-svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round"><rect x="1.8" y="3.8" width="12.4" height="8.4" rx="1.5" fill="currentColor" fill-opacity="0.14"/><path d="M2.4 10.2l3-2.6 2.2 1.8 2-1.8 4 2.6"/><circle cx="5.2" cy="6.4" r="0.9" fill="currentColor" stroke="none"/></svg>',
  svg: '<svg class="sa-svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linejoin="round"><path d="M8 2l5.6 6L8 14 2.4 8 8 2z" fill="currentColor" fill-opacity="0.15"/><circle cx="8" cy="8" r="1.7" fill="currentColor" stroke="none"/></svg>',
  img: '<svg class="sa-svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round"><rect x="2.2" y="2.6" width="11.6" height="10.8" rx="1.6" fill="currentColor" fill-opacity="0.14"/><circle cx="5.7" cy="6.1" r="1.1" fill="currentColor" stroke="none"/><path d="M2.6 11.4l3.3-3.1 2.4 2.2 1.8-1.6 3.3 2.5"/></svg>',
  book: '<svg class="sa-svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round"><path d="M8 4.2C6.7 3.3 4.6 3 2.5 3.3v8.8c2.1-.3 4.2 0 5.5.9 1.3-.9 3.4-1.2 5.5-.9V3.3c-2.1-.3-4.2 0-5.5.9z" fill="currentColor" fill-opacity="0.15"/><path d="M8 4.2v8.8"/></svg>',
  scan: '<svg class="sa-svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.45" stroke-linecap="round" stroke-linejoin="round"><path d="M2.4 5.2V3.2c0-.4.4-.8.8-.8h2M10.8 2.4h2c.4 0 .8.4.8.8v2M13.6 10.8v2c0 .4-.4.8-.8.8h-2M5.2 13.6h-2c-.4 0-.8-.4-.8-.8v-2"/><rect x="5" y="5" width="6" height="6" rx="0.8" fill="currentColor" fill-opacity="0.18"/></svg>',
  folio: '<svg class="sa-svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round"><rect x="2" y="2.8" width="12" height="10.4" rx="1.4" fill="currentColor" fill-opacity="0.12"/><path d="M8 2.8v10.4M4.2 6h1.6M4.2 8.4h1.6M10.2 6h1.6M10.2 8.4h1.6M10.2 10.6h1.2"/></svg>',
  app: '<svg class="sa-svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.45" stroke-linecap="round" stroke-linejoin="round"><path d="M4.2 4.2h7.6M4.2 8h7.6M4.2 11.8h5"/><circle cx="12.2" cy="11.6" r="1.6" fill="currentColor" fill-opacity="0.24"/></svg>',
  pdf: '<svg class="sa-svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round"><path d="M3.4 2.2h6.2l3 3v8.6H3.4V2.2z" fill="currentColor" fill-opacity="0.15"/><path d="M9.6 2.2v3h3"/><path d="M5.4 10.6c1.4-2.4 2.5-3.4 3.4-1.1.6 1.5-2.4 1.6-3.4 1.1z"/></svg>',
  vid: '<svg class="sa-svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round"><rect x="2.2" y="5.6" width="11.6" height="7.6" rx="1.4" fill="currentColor" fill-opacity="0.14"/><path d="M2.4 5.6l1.8-2.6h9.4l-1.8 2.6M6 3l-1.4 2.6M9.6 3L8.2 5.6"/></svg>',
  yt: '<svg class="sa-svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linejoin="round"><rect x="2" y="3.4" width="12" height="9.2" rx="2.2" fill="currentColor" fill-opacity="0.15"/><path d="M6.6 5.9l3.8 2.1-3.8 2.1V5.9z" fill="currentColor" stroke="none"/></svg>',
  aud: '<svg class="sa-svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.45" stroke-linecap="round" stroke-linejoin="round"><path d="M6.4 11.4V4.2l6.4-1.4v7.2"/><circle cx="4.8" cy="11.6" r="1.5" fill="currentColor" fill-opacity="0.25"/><circle cx="11.2" cy="10.2" r="1.5" fill="currentColor" fill-opacity="0.25"/></svg>',
  cad: '<svg class="sa-svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linejoin="round"><path d="M8 2.2l5 2.9v5.8L8 13.8l-5-2.9V5.1L8 2.2z" fill="currentColor" fill-opacity="0.14"/><path d="M8 8l5-2.9M8 8L3 5.1M8 8v5.8"/></svg>',
  mcp: '<svg class="sa-svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.45" stroke-linecap="round" stroke-linejoin="round"><path d="M9.2 2L4.2 8.8h3.6L6.8 14l5-6.8H8.2L9.2 2z" fill="currentColor" fill-opacity="0.18"/></svg>',
  ag: '<svg class="sa-svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.45" stroke-linejoin="round"><path d="M8 2.2l1.6 4.2 4.2 1.6-4.2 1.6L8 13.8l-1.6-4.2L2.2 8l4.2-1.6L8 2.2z" fill="currentColor" fill-opacity="0.16"/></svg>',
  uv: '<svg class="sa-svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.45" stroke-linecap="round" stroke-linejoin="round"><path d="M6.4 9.6l3.2-3.2M5.4 6.8L4 8.2a2.6 2.6 0 0 0 3.7 3.7l1.4-1.4M10.6 9.2L12 7.8a2.6 2.6 0 0 0-3.7-3.7L6.9 5.5"/></svg>',
  term: '<svg class="sa-svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.45" stroke-linecap="round" stroke-linejoin="round"><rect x="2" y="2.8" width="12" height="10.4" rx="1.8" fill="currentColor" fill-opacity="0.12"/><path d="M4.8 6.2L7.2 8 4.8 9.8M8.4 10.2h2.8"/></svg>',
};

export function saIcon(name) {
  return `<span class="sa-ico" aria-hidden="true">${SA_ICON_SVGS[name] || SA_ICON_SVGS.pkg}</span>`;
}
