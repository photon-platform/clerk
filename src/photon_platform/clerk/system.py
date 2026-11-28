"""Read-only system, disk, updates, and home-environment situational awareness."""

from __future__ import annotations

import getpass
import os
import platform
import re
import shutil
import socket
import subprocess
import time
from pathlib import Path
from typing import Any

from .config import ClerkConfig, load_config, load_services
from .context import classify_file_kind
from .service import probe_service_health

__all__ = [
    "build_system_dashboard",
    "get_disk_mounts",
    "get_host_vitals",
    "get_updates_status",
    "scan_directory_sizes",
]

_CACHE_TTL_SECONDS = 300.0
_UPDATES_CACHE: dict[str, Any] = {"ts": 0.0, "data": None}
_SIZES_CACHE: dict[tuple[str, bool], tuple[float, dict[str, Any]]] = {}

_VIRTUAL_FSTYPES = frozenset(
    {
        "proc",
        "sysfs",
        "devtmpfs",
        "devpts",
        "tmpfs",
        "cgroup",
        "cgroup2",
        "pstore",
        "securityfs",
        "debugfs",
        "tracefs",
        "configfs",
        "fusectl",
        "mqueue",
        "hugetlbfs",
        "autofs",
        "binfmt_misc",
        "squashfs",
        "overlay",
        "nsfs",
        "efivarfs",
        "fuse.portal",
        "fuse.gvfsd-fuse",
        "rpc_pipefs",
        "ramfs",
        "bpf",
    }
)

_SKIP_MOUNT_PREFIXES = ("/proc", "/sys", "/dev", "/run", "/snap", "/var/snap")

_APT_LINE_RE = re.compile(
    r"^(?P<name>[^/\s]+)/(?P<suite>\S+)\s+(?P<candidate>\S+)\s+\S+\s+\[upgradable from:\s*(?P<current>[^\]]+)\]"
)


def _format_duration(seconds: float) -> str:
    total = max(0, int(seconds))
    days, rem = divmod(total, 86400)
    hours, rem = divmod(rem, 3600)
    mins = rem // 60
    parts: list[str] = []
    if days:
        parts.append(f"{days}d")
    if hours or days:
        parts.append(f"{hours}h")
    parts.append(f"{mins}m")
    return " ".join(parts)


def _disk_severity(used_pct: float) -> str:
    if used_pct >= 90.0:
        return "danger"
    if used_pct >= 75.0:
        return "warn"
    return "ok"


def _read_os_pretty_name() -> str:
    os_release = Path("/etc/os-release")
    if os_release.is_file():
        try:
            for line in os_release.read_text(encoding="utf-8", errors="ignore").splitlines():
                if line.startswith("PRETTY_NAME="):
                    return line.split("=", 1)[1].strip().strip('"').strip("'")
        except OSError:
            pass
    return f"{platform.system()} {platform.release()}"


def _read_meminfo() -> dict[str, Any]:
    mem: dict[str, int] = {}
    meminfo = Path("/proc/meminfo")
    if meminfo.is_file():
        try:
            for line in meminfo.read_text(encoding="utf-8", errors="ignore").splitlines():
                if ":" not in line:
                    continue
                key, rest = line.split(":", 1)
                tokens = rest.strip().split()
                if not tokens:
                    continue
                try:
                    val_kb = int(tokens[0])
                except ValueError:
                    continue
                mem[key] = val_kb * 1024
        except OSError:
            pass

    total = mem.get("MemTotal", 0)
    available = mem.get("MemAvailable", mem.get("MemFree", 0))
    used = max(0, total - available)
    used_pct = round((used / total) * 100.0, 1) if total > 0 else 0.0

    swap_total = mem.get("SwapTotal", 0)
    swap_free = mem.get("SwapFree", 0)
    swap_used = max(0, swap_total - swap_free)
    swap_pct = round((swap_used / swap_total) * 100.0, 1) if swap_total > 0 else 0.0

    return {
        "total_bytes": total,
        "available_bytes": available,
        "used_bytes": used,
        "used_pct": used_pct,
        "severity": _disk_severity(used_pct),
        "swap_total_bytes": swap_total,
        "swap_used_bytes": swap_used,
        "swap_used_pct": swap_pct,
    }


def get_host_vitals() -> dict[str, Any]:
    """Return fast, read-only Linux host identity, CPU load, uptime, and memory metrics."""
    cpu_count = os.cpu_count() or 1
    load_avg = [0.0, 0.0, 0.0]
    try:
        raw_load = os.getloadavg()
        load_avg = [round(x, 2) for x in raw_load]
    except OSError:
        load_file = Path("/proc/loadavg")
        if load_file.is_file():
            try:
                parts = load_file.read_text(encoding="utf-8").split()
                load_avg = [round(float(parts[i]), 2) for i in range(3)]
            except (OSError, ValueError, IndexError):
                pass

    uptime_seconds = 0.0
    uptime_file = Path("/proc/uptime")
    if uptime_file.is_file():
        try:
            uptime_seconds = float(uptime_file.read_text(encoding="utf-8").split()[0])
        except (OSError, ValueError, IndexError):
            pass

    reboot_file = Path("/var/run/reboot-required")
    reboot_pkgs_file = Path("/var/run/reboot-required.pkgs")
    reboot_required = reboot_file.exists()
    reboot_pkgs: list[str] = []
    if reboot_pkgs_file.is_file():
        try:
            reboot_pkgs = [
                ln.strip()
                for ln in reboot_pkgs_file.read_text(encoding="utf-8", errors="ignore").splitlines()
                if ln.strip()
            ][:20]
        except OSError:
            pass

    return {
        "hostname": socket.gethostname(),
        "user": getpass.getuser(),
        "os_name": _read_os_pretty_name(),
        "kernel": platform.release(),
        "arch": platform.machine(),
        "python_version": platform.python_version(),
        "cpu_count": cpu_count,
        "load_avg": load_avg,
        "load_pct": round(min(999.0, (load_avg[0] / cpu_count) * 100.0), 1),
        "uptime_seconds": int(uptime_seconds),
        "uptime_human": _format_duration(uptime_seconds),
        "memory": _read_meminfo(),
        "reboot_required": reboot_required,
        "reboot_pkgs": reboot_pkgs,
    }


def _unescape_mount_path(raw: str) -> str:
    return (
        raw.replace("\\040", " ")
        .replace("\\011", "\t")
        .replace("\\012", "\n")
        .replace("\\134", "\\")
    )


_VIRTUAL_TOP_DIRS = frozenset({"proc", "sys", "dev", "run", ".sandbox"})


def _read_real_mounts_from_mountinfo() -> list[tuple[str, str, str]]:
    """Parse ``/proc/self/mountinfo`` returning ``(device, mountpoint, fstype)`` for real mounts.

    Filters out pseudo filesystems and subdirectory bind mounts (where the mount
    root inside the block device is a nested path rather than ``/`` or a btrfs
    top-level subvolume like ``/@`` or ``/@home``).
    """
    mi = Path("/proc/self/mountinfo")
    if not mi.is_file():
        return []
    try:
        lines = mi.read_text(encoding="utf-8", errors="ignore").splitlines()
    except OSError:
        return []

    raw_rows: list[tuple[str, str, str, str]] = []
    for line in lines:
        if " - " not in line:
            continue
        left, right = line.split(" - ", 1)
        lparts = left.split()
        rparts = right.split()
        if len(lparts) < 5 or len(rparts) < 2:
            continue
        mount_root = _unescape_mount_path(lparts[3])
        mountpoint = _unescape_mount_path(lparts[4])
        fstype = rparts[0]
        device = _unescape_mount_path(rparts[1])

        if fstype in _VIRTUAL_FSTYPES:
            continue
        if any(mountpoint == p or mountpoint.startswith(p + "/") for p in _SKIP_MOUNT_PREFIXES):
            continue
        if device.startswith("/dev/loop"):
            continue
        # Skip subdirectory bind mounts (keep root "/" or top-level btrfs subvolumes like "/@home")
        is_btrfs_subvol = fstype == "btrfs" and mount_root.startswith("/@") and "/" not in mount_root[2:]
        if mount_root != "/" and not is_btrfs_subvol:
            continue
        raw_rows.append((device, mountpoint, fstype, mount_root))

    # Deduplicate by (device, mount_root) keeping the shortest canonical mountpoint
    best: dict[tuple[str, str], tuple[str, str, str]] = {}
    for device, mountpoint, fstype, mount_root in raw_rows:
        key = (device, mount_root)
        prev = best.get(key)
        if prev is None or len(mountpoint) < len(prev[1]):
            best[key] = (device, mountpoint, fstype)
    return list(best.values())


def get_disk_mounts() -> list[dict[str, Any]]:
    """Return real mounted filesystems with capacity metrics (excluding bind/virtual mounts)."""
    home_str = str(Path.home().resolve())
    seen_targets: set[str] = set()
    mounts: list[dict[str, Any]] = []

    candidates = _read_real_mounts_from_mountinfo()
    if not candidates:
        mounts_file = Path("/proc/mounts")
        if mounts_file.is_file():
            try:
                seen_devs: set[str] = set()
                for line in mounts_file.read_text(encoding="utf-8", errors="ignore").splitlines():
                    parts = line.split()
                    if len(parts) < 3:
                        continue
                    device, raw_mp, fstype = parts[0], parts[1], parts[2]
                    mp = _unescape_mount_path(raw_mp)
                    if fstype in _VIRTUAL_FSTYPES or device.startswith("/dev/loop"):
                        continue
                    if any(mp == p or mp.startswith(p + "/") for p in _SKIP_MOUNT_PREFIXES):
                        continue
                    if device in seen_devs:
                        continue
                    seen_devs.add(device)
                    candidates.append((device, mp, fstype))
            except OSError:
                pass

    for device, mp, fstype in candidates:
        if mp in seen_targets:
            continue
        try:
            usage = shutil.disk_usage(mp)
        except OSError:
            continue
        if usage.total <= 0:
            continue
        seen_targets.add(mp)
        used_pct = round((usage.used / usage.total) * 100.0, 1)
        mounts.append(
            {
                "device": device,
                "mountpoint": mp,
                "fstype": fstype,
                "total_bytes": usage.total,
                "used_bytes": usage.used,
                "free_bytes": usage.free,
                "used_pct": used_pct,
                "severity": _disk_severity(used_pct),
                "is_root": mp == "/",
                "is_home": mp == home_str or (mp != "/" and home_str.startswith(mp + "/")),
            }
        )

    if not mounts:
        try:
            usage = shutil.disk_usage("/")
            used_pct = round((usage.used / usage.total) * 100.0, 1) if usage.total else 0.0
            mounts.append(
                {
                    "device": "rootfs",
                    "mountpoint": "/",
                    "fstype": "unknown",
                    "total_bytes": usage.total,
                    "used_bytes": usage.used,
                    "free_bytes": usage.free,
                    "used_pct": used_pct,
                    "severity": _disk_severity(used_pct),
                    "is_root": True,
                    "is_home": True,
                }
            )
        except OSError:
            pass

    # Keep root first, then home, then largest partitions
    mounts.sort(key=lambda m: (not m["is_root"], not m["is_home"], -m["total_bytes"]))
    return mounts


def get_path_disk_usage(path: Path, mounts: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """Return disk partition metrics for the filesystem containing ``path``."""
    resolved = path.expanduser().resolve()
    try:
        usage = shutil.disk_usage(resolved)
    except OSError:
        usage = shutil.disk_usage("/")
    used_pct = round((usage.used / usage.total) * 100.0, 1) if usage.total > 0 else 0.0

    matched_mount = "/"
    matched_fstype = ""
    matched_device = ""
    resolved_str = str(resolved)
    for m in sorted(mounts or get_disk_mounts(), key=lambda x: len(x["mountpoint"]), reverse=True):
        mp = m["mountpoint"]
        if mp == "/" or resolved_str == mp or resolved_str.startswith(mp + "/"):
            matched_mount = mp
            matched_fstype = m["fstype"]
            matched_device = m["device"]
            break

    return {
        "mountpoint": matched_mount,
        "device": matched_device,
        "fstype": matched_fstype,
        "total_bytes": usage.total,
        "used_bytes": usage.used,
        "free_bytes": usage.free,
        "used_pct": used_pct,
        "severity": _disk_severity(used_pct),
    }


def _probe_uv_toolchain() -> dict[str, Any]:
    uv_bin = shutil.which("uv")
    uv_version = ""
    if uv_bin:
        try:
            out = subprocess.check_output(
                [uv_bin, "--version"],
                stderr=subprocess.DEVNULL,
                text=True,
                timeout=2.0,
            ).strip()
            uv_version = out
        except (OSError, subprocess.SubprocessError):
            pass

    tools_dir = Path.home() / ".local" / "share" / "uv" / "tools"
    tools: list[str] = []
    if tools_dir.is_dir():
        try:
            tools = sorted(
                e.name for e in tools_dir.iterdir() if e.is_dir() and not e.name.startswith(".")
            )
        except OSError:
            pass

    return {
        "uv_version": uv_version or "not found",
        "python_version": platform.python_version(),
        "uv_tools": tools,
        "uv_tool_count": len(tools),
    }


def _probe_flatpak_count() -> int | None:
    fp = shutil.which("flatpak")
    if not fp:
        return None
    try:
        out = subprocess.check_output(
            [fp, "list", "--app", "--columns=application"],
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=2.5,
        )
        return len([ln for ln in out.splitlines() if ln.strip()])
    except (OSError, subprocess.SubprocessError):
        return None


def get_updates_status(*, refresh: bool = False) -> dict[str, Any]:
    """Check local APT cache upgradable packages, cache freshness, and uv toolchain.

    Strictly read-only and offline (reads local APT cache; never requires sudo or
    network access).
    """
    now = time.monotonic()
    if (
        not refresh
        and _UPDATES_CACHE["data"] is not None
        and (now - _UPDATES_CACHE["ts"]) < _CACHE_TTL_SECONDS
    ):
        return dict(_UPDATES_CACHE["data"])

    apt_last_ts: float | None = None
    apt_lists = Path("/var/lib/apt/lists")
    if apt_lists.is_dir():
        try:
            mtimes = [e.stat().st_mtime for e in apt_lists.iterdir() if e.is_file()]
            if mtimes:
                apt_last_ts = max(mtimes)
            else:
                apt_last_ts = apt_lists.stat().st_mtime
        except OSError:
            pass

    packages: list[dict[str, Any]] = []
    apt_available = False
    apt_bin = shutil.which("apt")
    if apt_bin:
        try:
            proc = subprocess.run(
                [apt_bin, "list", "--upgradable"],
                capture_output=True,
                text=True,
                timeout=4.5,
                check=False,
                env={**os.environ, "LANG": "C.UTF-8"},
            )
            if proc.returncode == 0:
                apt_available = True
                for line in proc.stdout.splitlines():
                    m = _APT_LINE_RE.match(line.strip())
                    if not m:
                        continue
                    suite = m.group("suite")
                    packages.append(
                        {
                            "name": m.group("name"),
                            "suite": suite,
                            "current": m.group("current").strip(),
                            "candidate": m.group("candidate").strip(),
                            "security": "security" in suite.lower(),
                        }
                    )
        except (OSError, subprocess.SubprocessError):
            pass

    # Fallback: read update-notifier summary if apt list could not inspect cache
    notifier_regular: int | None = None
    notifier_security: int | None = None
    notifier = Path("/var/lib/update-notifier/updates-available")
    if notifier.is_file():
        try:
            content = notifier.read_text(encoding="utf-8", errors="ignore")
            m_reg = re.search(r"(\d+)\s+updates?\s+can\s+be\s+applied", content)
            m_sec = re.search(r"(\d+)\s+of\s+these\s+updates?\s+(?:is|are)\s+standard\s+security", content)
            if m_reg:
                notifier_regular = int(m_reg.group(1))
            if m_sec:
                notifier_security = int(m_sec.group(1))
        except OSError:
            pass

    upgradable_count = len(packages) if apt_available else (notifier_regular or 0)
    security_count = (
        sum(1 for p in packages if p["security"])
        if apt_available
        else (notifier_security or 0)
    )
    packages.sort(key=lambda p: (not p["security"], p["name"]))

    age_str = ""
    if apt_last_ts is not None:
        age_str = _format_duration(max(0.0, time.time() - apt_last_ts)) + " ago"

    data: dict[str, Any] = {
        "apt_available": apt_available or notifier_regular is not None,
        "apt_upgradable_count": upgradable_count,
        "apt_security_count": security_count,
        "apt_packages": packages[:50],
        "apt_last_updated_ts": apt_last_ts,
        "apt_last_updated_age": age_str,
        "upgrade_command": "sudo apt update && sudo apt upgrade",
        "flatpak_app_count": _probe_flatpak_count(),
        "toolchain": _probe_uv_toolchain(),
        "checked_at": time.time(),
    }
    _UPDATES_CACHE["ts"] = now
    _UPDATES_CACHE["data"] = data
    return dict(data)


def _probe_git_summary(repo_path: Path) -> dict[str, Any] | None:
    if not (repo_path / ".git").exists():
        return None
    try:
        branch = subprocess.check_output(
            ["git", "rev-parse", "--abbrev-ref", "HEAD"],
            cwd=repo_path,
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=2.0,
        ).strip()
        porcelain = subprocess.check_output(
            ["git", "--no-optional-locks", "status", "--porcelain"],
            cwd=repo_path,
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=2.0,
        )
        dirty_count = len([ln for ln in porcelain.splitlines() if ln.strip()])
        return {
            "path": str(repo_path),
            "name": repo_path.name,
            "branch": branch,
            "dirty_count": dirty_count,
            "is_dirty": dirty_count > 0,
        }
    except (OSError, subprocess.SubprocessError):
        return None


def _probe_trash_summary() -> dict[str, Any]:
    trash_files = Path.home() / ".local" / "share" / "Trash" / "files"
    if not trash_files.is_dir():
        return {"exists": False, "path": str(trash_files), "item_count": 0, "size_bytes": 0}
    item_count = 0
    size_bytes = 0
    budget_end = time.monotonic() + 0.35
    try:
        top_entries = list(os.scandir(trash_files))
        item_count = len(top_entries)
        stack = [Path(e.path) for e in top_entries]
        visited = 0
        while stack and visited < 4000 and time.monotonic() < budget_end:
            cur = stack.pop()
            visited += 1
            try:
                st = cur.lstat()
                if cur.is_dir() and not cur.is_symlink():
                    for child in os.scandir(cur):
                        stack.append(Path(child.path))
                else:
                    size_bytes += st.st_size
            except OSError:
                continue
    except OSError:
        pass
    return {
        "exists": True,
        "path": str(trash_files),
        "item_count": item_count,
        "size_bytes": size_bytes,
    }


def _probe_failed_user_units() -> list[str]:
    sc = shutil.which("systemctl")
    if not sc:
        return []
    try:
        proc = subprocess.run(
            [sc, "--user", "--failed", "--no-legend", "--plain"],
            capture_output=True,
            text=True,
            timeout=1.5,
            check=False,
        )
        if proc.returncode != 0:
            return []
        return [ln.split()[0] for ln in proc.stdout.splitlines() if ln.strip()][:20]
    except (OSError, subprocess.SubprocessError):
        return []


def _quick_places(scope: str, cfg: ClerkConfig) -> list[dict[str, Any]]:
    home = Path.home().resolve()
    if scope == "root":
        candidates = [
            ("Home (~)", home, "home", True),
            ("PROJECTS Fleet", cfg.projects_dir, "workspace", True),
            ("/etc", Path("/etc"), "config", True),
            ("/var/log", Path("/var/log"), "logs", True),
            ("/opt", Path("/opt"), "apps", True),
            ("/tmp", Path("/tmp"), "temp", True),
            ("/mnt", Path("/mnt"), "mounts", True),
            ("/media", Path("/media"), "media", True),
        ]
    else:
        candidates = [
            ("PROJECTS Fleet", cfg.projects_dir, "workspace", True),
            (".photon Dotfiles", home / ".photon", "dotfiles", True),
            ("Downloads", home / "Downloads", "downloads", True),
            ("Documents", home / "Documents", "docs", True),
            ("Desktop", home / "Desktop", "desktop", True),
            (".config", home / ".config", "config", True),
            (".cache", home / ".cache", "cache", True),
            (".local/share", home / ".local" / "share", "local", True),
            (".gemini", home / ".gemini", "ai", True),
            ("System Root (/)", Path("/"), "root", True),
        ]

    places: list[dict[str, Any]] = []
    for label, target, tag, is_dir in candidates:
        if target.exists():
            places.append(
                {
                    "label": label,
                    "path": str(target),
                    "tag": tag,
                    "is_dir": is_dir,
                    "has_git": (target / ".git").exists(),
                    "name": target.name or "/",
                }
            )
    return places


def _count_entries(directory: Path) -> dict[str, int]:
    dirs = 0
    files = 0
    hidden = 0
    try:
        with os.scandir(directory) as it:
            for entry in it:
                if entry.name.startswith("."):
                    hidden += 1
                try:
                    if entry.is_dir(follow_symlinks=False):
                        dirs += 1
                    else:
                        files += 1
                except OSError:
                    continue
    except OSError:
        pass
    return {"total": dirs + files, "dirs": dirs, "files": files, "hidden": hidden}


def build_system_dashboard(
    path: Path | str,
    *,
    config: ClerkConfig | None = None,
    refresh: bool = False,
) -> dict[str, Any]:
    """Assemble fast situational awareness for Root (``/``), Home (``~``), or any folder."""
    cfg = config or load_config()
    resolved = Path(path).expanduser().resolve()
    home = Path.home().resolve()

    if resolved == Path("/"):
        scope = "root"
    elif resolved == home:
        scope = "home"
    else:
        scope = "filesystem"

    mounts = get_disk_mounts()
    disk = get_path_disk_usage(resolved, mounts=mounts)
    vitals = get_host_vitals()
    updates = get_updates_status(refresh=refresh)
    entries = _count_entries(resolved) if resolved.is_dir() else {"total": 0, "dirs": 0, "files": 0, "hidden": 0}

    services_summary: list[dict[str, Any]] = []
    if scope in {"root", "home"}:
        for svc in load_services(cfg):
            st = probe_service_health(svc)
            services_summary.append({**svc.to_dict(), "status": st})

    payload: dict[str, Any] = {
        "scope": scope,
        "path": str(resolved),
        "name": resolved.name or "/",
        "home_path": str(home),
        "projects_dir": str(cfg.projects_dir),
        "disk": disk,
        "vitals": vitals,
        "mounts": mounts,
        "updates": updates,
        "entries": entries,
        "services": services_summary,
        "failed_user_units": _probe_failed_user_units() if scope in {"root", "home"} else [],
        "quick_places": _quick_places(scope, cfg),
    }

    if scope == "home":
        photon_path = home / ".photon"
        if not photon_path.exists():
            photon_path = cfg.projects_dir / "photon-platform" / ".photon"
        dotfiles = _probe_git_summary(photon_path.resolve()) if photon_path.exists() else None
        payload["home"] = {
            "dotfiles": dotfiles,
            "trash": _probe_trash_summary(),
            "projects_exists": cfg.projects_dir.is_dir(),
        }

    return payload


def scan_directory_sizes(
    path: Path | str,
    *,
    max_items: int = 30,
    include_hidden: bool = True,
    refresh: bool = False,
    timeout_s: float = 12.0,
) -> dict[str, Any]:
    """Compute top-level child disk usage for ``path`` using ``du`` with TTL caching.

    Uses ``--one-file-system`` so scanning ``/`` never stalls on virtual or remote
    filesystems, and enriches direct child mountpoints (such as a separate ``/home``
    partition) with their real ``statvfs`` used bytes.
    """
    resolved = Path(path).expanduser().resolve()
    cache_key = (str(resolved), include_hidden)
    now = time.monotonic()
    if not refresh and cache_key in _SIZES_CACHE:
        cached_ts, cached_val = _SIZES_CACHE[cache_key]
        if (now - cached_ts) < _CACHE_TTL_SECONDS:
            return {**cached_val, "cached": True}

    t0 = time.monotonic()
    mounts = get_disk_mounts()
    mount_by_path = {m["mountpoint"]: m for m in mounts}
    disk = get_path_disk_usage(resolved, mounts=mounts)

    du_bin = shutil.which("du")
    raw_sizes: dict[Path, int] = {}
    partial = False

    if du_bin and resolved.is_dir():
        try:
            proc = subprocess.run(
                [du_bin, "-B1", "--max-depth=1", "--one-file-system", str(resolved)],
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                text=True,
                timeout=timeout_s,
                check=False,
            )
            if proc.returncode != 0:
                partial = True
            for line in proc.stdout.splitlines():
                parts = line.split("\t", 1)
                if len(parts) != 2:
                    continue
                try:
                    sz = int(parts[0].strip())
                except ValueError:
                    continue
                p = Path(parts[1].strip())
                raw_sizes[p] = sz
        except subprocess.TimeoutExpired:
            partial = True
        except OSError:
            partial = True

    items: list[dict[str, Any]] = []
    try:
        with os.scandir(resolved) as it:
            children = list(it)
    except OSError:
        children = []

    for entry in children:
        if resolved == Path("/") and entry.name in _VIRTUAL_TOP_DIRS:
            continue
        is_hidden = entry.name.startswith(".")
        if not include_hidden and is_hidden:
            continue
        child_path = Path(entry.path)
        try:
            is_dir = entry.is_dir(follow_symlinks=False)
            is_symlink = entry.is_symlink()
            st = entry.stat(follow_symlinks=False)
        except OSError:
            continue

        mount_info = mount_by_path.get(str(child_path))
        is_mount = mount_info is not None

        if is_dir and not is_symlink:
            size_bytes = raw_sizes.get(child_path, st.st_size)
            # If child is a separate mount skipped by --one-file-system, show its actual used bytes
            if is_mount and mount_info and size_bytes <= 16384:
                size_bytes = int(mount_info["used_bytes"])
        else:
            size_bytes = st.st_size

        items.append(
            {
                "name": entry.name,
                "path": str(child_path),
                "is_dir": is_dir,
                "is_symlink": is_symlink,
                "is_hidden": is_hidden,
                "is_mount": is_mount,
                "mount_fstype": mount_info["fstype"] if mount_info else None,
                "has_git": is_dir and not is_symlink and (child_path / ".git").exists(),
                "file_kind": "dir" if is_dir else classify_file_kind(child_path),
                "size_bytes": max(0, size_bytes),
            }
        )

    items.sort(key=lambda x: (-x["size_bytes"], x["name"].casefold()))
    sum_children = sum(i["size_bytes"] for i in items)
    total_bytes = max(raw_sizes.get(resolved, 0), sum_children)
    denom = max(1, total_bytes)
    top_items = items[:max_items]
    for item in top_items:
        item["share_pct"] = round((item["size_bytes"] / denom) * 100.0, 1)

    result: dict[str, Any] = {
        "path": str(resolved),
        "total_bytes": total_bytes,
        "total_entries": len(items),
        "disk": disk,
        "elapsed_ms": round((time.monotonic() - t0) * 1000.0, 1),
        "partial": partial,
        "cached": False,
        "include_hidden": include_hidden,
        "items": top_items,
    }
    _SIZES_CACHE[cache_key] = (time.monotonic(), result)
    return result
