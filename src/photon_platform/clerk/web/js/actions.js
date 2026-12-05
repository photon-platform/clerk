/** Registered action execution, site/folio launchers, external tools, and clipboard ops. */

import {
  state,
  hooks,
  apiPost,
  isPhotonApp,
  showToast,
  showConsoleOutput,
  startStreamingConsole,
} from "./state.js";
import {
  activeTab,
  getSelectedPathsForOp,
  updateClipboardIndicator,
} from "./tabs.js";

export async function runRegisteredAction(actionId, params = {}, dryRun = false) {
  const tab = activeTab();
  const statusEl = document.getElementById("status-info");
  if (statusEl) statusEl.textContent = `Running ${actionId}...`;
  try {
    const res = await apiPost("/api/actions/run_stream", {
      path: tab.path,
      action_id: actionId,
      params,
      dry_run: dryRun,
    });
    if (res.streaming && res.run_id) {
      startStreamingConsole(res.run_id, actionId);
      return await new Promise((resolve) => {
        state.streamResolvers.set(res.run_id, resolve);
      });
    }
    showConsoleOutput(res);
    showToast(`${actionId}: ${res.ok ? "ok" : "failed"}`, { variant: res.ok ? "ok" : "err" });
    if (statusEl) statusEl.textContent = `${actionId} done`;
    return res;
  } catch (err) {
    showToast(`Action error: ${err.message}`, { variant: "err" });
    return null;
  }
}

export async function cancelActiveAction() {
  const runId = state.activeStreamRunId;
  if (!runId) return;
  const stopBtn = document.getElementById("btn-console-stop");
  if (stopBtn) stopBtn.disabled = true;
  try {
    const res = await apiPost(`/api/actions/cancel/${encodeURIComponent(runId)}`, {});
    if (res.cancelled) {
      showToast("Cancelling running action…", { ttl: 2000 });
    }
  } catch (err) {
    showToast(`Cancel failed: ${err.message}`, { variant: "err" });
  }
}


export async function launchRepoSite(repoPath, { target = null, subpath = "", relUrl = null } = {}) {
  const effectiveTarget = target || (isPhotonApp() ? "app" : "tab");
  if (effectiveTarget === "tab" && relUrl) {
    window.open(relUrl, "_blank", "noopener");
    showToast("Opened website in new tab", { variant: "ok", ttl: 2000 });
    return;
  }
  try {
    const apiTarget = effectiveTarget === "tab" ? "url" : effectiveTarget;
    const res = await apiPost("/api/site/launch", {
      path: repoPath,
      target: apiTarget,
      subpath: subpath || "",
    });
    if (!res.ok) {
      showToast(res.error || "Unable to open website", { variant: "err" });
      return;
    }
    if (effectiveTarget === "tab" && res.rel_url) {
      window.open(res.rel_url, "_blank", "noopener");
      showToast("Opened website in new tab", { variant: "ok", ttl: 2000 });
      return;
    }
    showToast(
      apiTarget === "browser" ? `Opened website in browser` : `Opened site window`,
      { variant: "ok", ttl: 2500 }
    );
  } catch (err) {
    showToast(`Site launch failed: ${err.message}`, { variant: "err" });
  }
}

export async function launchRepoFolio(repoPath, { target = null } = {}) {
  const effectiveTarget = target || (isPhotonApp() ? "app" : "tab");
  const statusEl = document.getElementById("status-info");
  if (statusEl) statusEl.textContent = "Starting Folio Review...";
  try {
    const apiTarget = effectiveTarget === "tab" ? "url" : effectiveTarget;
    const res = await apiPost("/api/folio/launch", {
      path: repoPath,
      target: apiTarget,
    });
    if (!res.ok) {
      showToast(res.error || "Folio Review failed to start", { variant: "err", ttl: 6000 });
      if (statusEl) statusEl.textContent = "Folio launch failed";
      return;
    }
    if (effectiveTarget === "tab" && res.url) {
      window.open(res.url, "_blank", "noopener");
    }
    const suffix = res.reused ? " (reused)" : "";
    showToast(`Folio Review live at :${res.port}${suffix}`, { variant: "ok", ttl: 3000 });
    if (statusEl) statusEl.textContent = `Folio :${res.port} ready`;
    if (activeTab().mode === "dashboard") hooks.loadCurrentView?.();
  } catch (err) {
    showToast(`Folio launch failed: ${err.message}`, { variant: "err" });
    if (statusEl) statusEl.textContent = "Folio error";
  }
}

export async function stopRepoFolio({ path = null, port = null } = {}) {
  try {
    const res = await apiPost("/api/folio/stop", { path, port });
    if (!res.ok) {
      showToast(res.error || "Could not stop Folio server", { variant: "err" });
      return;
    }
    showToast(`Stopped Folio Review :${res.session?.port ?? port ?? ""}`, { variant: "ok", ttl: 2500 });
    if (activeTab().mode === "dashboard") hooks.loadCurrentView?.();
  } catch (err) {
    showToast(`Stop Folio failed: ${err.message}`, { variant: "err" });
  }
}

export async function openExternal(path, mode = "default", paths = []) {
  try {
    const res = await apiPost("/api/open", { path, mode, paths });
    if (!res.ok) showToast(res.error || "Launch failed", { variant: "err" });
    else showToast(`Opened with ${res.mode}`, { variant: "ok", ttl: 2000 });
  } catch (err) {
    showToast(`Open failed: ${err.message}`, { variant: "err" });
  }
}

export async function setClipboard(mode) {
  const paths = getSelectedPathsForOp();
  if (!paths.length) return;
  const res = await apiPost("/api/clipboard", { mode, paths });
  state.clipboard = res;
  updateClipboardIndicator();
  if (activeTab().mode === "files") hooks.renderMillerColumns?.();
  showToast(`${mode === "cut" ? "Cut" : "Yanked"} ${paths.length} item(s)`, { ttl: 2000 });
}

export async function pasteClipboard() {
  if (state.clipboard.mode === "clear" || !state.clipboard.paths.length) {
    showToast("Clipboard is empty", { ttl: 2000 });
    return;
  }
  const destDir = activeTab().path;
  const endpoint = state.clipboard.mode === "cut" ? "/api/fs/move" : "/api/fs/copy";
  const res = await apiPost(endpoint, { sources: state.clipboard.paths, dest_dir: destDir });
  showToast(res.message || (res.ok ? "Pasted" : "Paste failed"), { variant: res.ok ? "ok" : "err" });
  if (res.ok && state.clipboard.mode === "cut") {
    state.clipboard = await apiPost("/api/clipboard", { mode: "clear", paths: [] });
    updateClipboardIndicator();
  }
  hooks.loadCurrentView?.();
}


export function activeRepoPathForLaunch() {
  return (
    state.inspectData?.repo?.path ||
    state.listData?.context?.project_root ||
    activeTab().path
  );
}

export function launchActiveRepoSite({ alternate = false } = {}) {
  const repoPath = activeRepoPathForLaunch();
  const relUrl = state.inspectData?.site?.url || null;
  const target = alternate ? (isPhotonApp() ? "browser" : "app") : null;
  launchRepoSite(repoPath, { target, relUrl });
}

export function launchActiveRepoFolio({ alternate = false } = {}) {
  const repoPath = activeRepoPathForLaunch();
  const target = alternate ? (isPhotonApp() ? "browser" : "app") : null;
  launchRepoFolio(repoPath, { target });
}


export async function clearFileClipboard() {
  state.clipboard = await apiPost("/api/clipboard", { mode: "clear", paths: [] });
  updateClipboardIndicator();
  if (activeTab().mode === "files") hooks.renderMillerColumns?.();
  showToast("Cleared file clipboard", { ttl: 1600 });
}
