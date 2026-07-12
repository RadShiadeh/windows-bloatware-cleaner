"""
Windows Cleanup Script (Extended)
=================================
Removes bloatware, disables OEM/telemetry services, disables AI features
(Copilot/Recall/etc.), disables Bing web search, disables OneDrive, and cleans
startup entries.

Run as Administrator: right-click -> "Run as administrator" or via elevated terminal.

Usage:
    python cleanup.py             # Interactive mode (asks before each section)
    python cleanup.py --auto      # Auto mode (runs everything without prompting)
    python cleanup.py --dry-run   # Preview mode (shows what would be done, no changes)
    python cleanup.py --no-restore-point   # Skip creating a system restore point first
"""

import subprocess
import sys
import ctypes
import argparse
import os
import datetime
import json

# ─────────────────────────────────────────────
# CONFIG
# ─────────────────────────────────────────────

APPX_BLOATWARE = [
    ("Cortana",              "Microsoft.549981C3F5F10"),
    ("Phone Link",           "*YourPhone*"),
    ("Xbox Apps",            "*xbox*"),
    ("Bing Weather",         "*bingweather*"),
    ("Bing News",            "*bingnews*"),
    ("MSN News",             "*Microsoft.News*"),
    ("Solitaire",            "*MicrosoftSolitaireCollection*"),
    ("Clipchamp",            "*clipchamp*"),
    ("MS Teams (personal)",  "*MicrosoftTeams*"),
    ("Get Help",             "*gethelp*"),
    ("Tips",                 "*microsoft.tips*"),
    ("Feedback Hub",         "*feedbackhub*"),
    ("Maps",                 "*maps*"),
    ("Mixed Reality Portal", "*mixedreality*"),
    ("Sticky Notes",         "*MicrosoftStickyNotes*"),
    ("3D Viewer",            "*Microsoft3DViewer*"),
    ("Power Automate",       "*PowerAutomateDesktop*"),
    ("Copilot",              "*Microsoft.Copilot*"),
    ("Copilot (client)",     "*MicrosoftWindows.Client.CoPilot*"),
    ("People App",           "*people*"),
    ("Widgets",              "*WebExperience*"),
    ("Skype",                "*SkypeApp*"),
    ("Zune Music",           "*ZuneMusic*"),
    ("Zune Video",           "*ZuneVideo*"),
    ("Family Safety",        "*Family*"),
    ("Quick Assist",         "*QuickAssist*"),
    ("To Do",                "*Todos*"),
]

# Services to disable (name, display description)
SERVICES_TO_DISABLE = [
    ("TouchpointAnalyticsClientService", "HP Telemetry / Analytics"),
    ("HPCommRecovery",                   "HP Recovery Service"),
    ("HPPrintScanDoctorService",         "HP Print Scan Doctor"),
    ("DtsApo4Service",                   "HP Audio Enhancement (DTS)"),
    ("WMIRegistrationService",           "HP WMI Hooks (OEM-specific, usually safe to disable)"),
    ("PnkBstrA",                         "PunkBuster Anti-cheat leftover (only safe if you don't play older anti-cheat games)"),
    ("GameInputRedistService",           "Game Input Redist (not needed at startup)"),
]

# Startup entries to remove from the Run keys (display name / registry value name)
STARTUP_REGISTRY_KEYS = [
    "OMEN Command Center",
    "HPSystemEventUtility",
    "HPAudioSwitch",
    "Wallpaper Engine",
]

# Scheduled tasks tied to telemetry/diagnostics
TELEMETRY_TASKS = [
    r"\Microsoft\Windows\Application Experience\Microsoft Compatibility Appraiser",
    r"\Microsoft\Windows\Application Experience\ProgramDataUpdater",
    r"\Microsoft\Windows\Autochk\Proxy",
    r"\Microsoft\Windows\Customer Experience Improvement Program\Consolidator",
    r"\Microsoft\Windows\Customer Experience Improvement Program\UsbCeip",
    r"\Microsoft\Windows\DiskDiagnostic\Microsoft-Windows-DiskDiagnosticDataCollector",
]

# Scheduled tasks tied to Recall / snapshot indexing (best-effort; names vary by build)
RECALL_TASKS = [
    r"\Microsoft\Windows\Recall\Recall Indexer",
    r"\Microsoft\Windows\AI\RecallSnapshotTask",
]

LOG_FILE = "cleanup_log.json"

# ─────────────────────────────────────────────
# HELPERS
# ─────────────────────────────────────────────

GREEN  = "\033[92m"
YELLOW = "\033[93m"
RED    = "\033[91m"
CYAN   = "\033[96m"
RESET  = "\033[0m"
BOLD   = "\033[1m"

CHANGE_LOG = []


def banner():
    print(f"""
{CYAN}{BOLD}╔═════════════════════════════════════════════════╗
║ Windows Cleanup Script (Extended)               ║
║ github.com/RadShiadeh/windows-bloatware-cleaner ║
╚═════════════════════════════════════════════════╝{RESET}
""")


def ok(msg):    print(f"  {GREEN}✓{RESET} {msg}")
def warn(msg):  print(f"  {YELLOW}!{RESET} {msg}")
def err(msg):   print(f"  {RED}✗{RESET} {msg}")
def info(msg):  print(f"  {CYAN}→{RESET} {msg}")
def head(msg):  print(f"\n{BOLD}{msg}{RESET}\n" + "─" * 50)


def is_admin():
    try:
        return ctypes.windll.shell32.IsUserAnAdmin()
    except Exception:
        return False


def ask(prompt, auto):
    if auto:
        return True
    ans = input(f"\n{YELLOW}?{RESET} {prompt} [Y/n]: ").strip().lower()
    return ans in ("", "y", "yes")


def log_change(category, action, detail, success, extra=None):
    """Log an attempted change with its actual outcome, so the log can be
    used to review or undo what really happened (not just what was tried)."""
    entry = {
        "timestamp": datetime.datetime.now().isoformat(timespec="seconds"),
        "category": category,
        "action": action,
        "detail": detail,
        "success": bool(success),
    }
    if extra:
        entry.update(extra)
    CHANGE_LOG.append(entry)


def save_log(dry_run):
    if dry_run or not CHANGE_LOG:
        return
    try:
        existing = []
        if os.path.exists(LOG_FILE):
            with open(LOG_FILE, "r", encoding="utf-8") as f:
                existing = json.load(f)
        existing.extend(CHANGE_LOG)
        with open(LOG_FILE, "w", encoding="utf-8") as f:
            json.dump(existing, f, indent=2)
        applied = sum(1 for e in CHANGE_LOG if e["success"])
        info(f"Change log written to {LOG_FILE} "
             f"({len(CHANGE_LOG)} attempts, {applied} applied this run)")
    except Exception as e:
        warn(f"Could not write log file: {e}")


def run_ps(command, dry_run=False):
    """Run a PowerShell command, return (success, stdout, stderr)."""
    if dry_run:
        info(f"[DRY RUN] Would run: {command}")
        return True, "", ""
    result = subprocess.run(
        ["powershell", "-NoProfile", "-Command", command],
        capture_output=True, text=True
    )
    return result.returncode == 0, result.stdout.strip(), result.stderr.strip()


def run_sc(args, dry_run=False):
    if dry_run:
        info(f"[DRY RUN] Would run: sc {' '.join(args)}")
        return True
    result = subprocess.run(["sc"] + args, capture_output=True, text=True)
    return result.returncode == 0


def run_reg(cmd, dry_run=False):
    if dry_run:
        info(f"[DRY RUN] Would run: {cmd}")
        return True
    result = subprocess.run(cmd, capture_output=True, text=True, shell=True)
    return result.returncode == 0


def query_reg_value(reg_path, value_name):
    """Return the current data for a registry value, or None if it doesn't exist.
    Used to snapshot values before deleting them so the log is restorable."""
    result = subprocess.run(
        f'reg query "{reg_path}" /v "{value_name}"',
        capture_output=True, text=True, shell=True
    )
    if result.returncode != 0:
        return None
    # Output format:  <value_name>    REG_SZ    <data>
    for line in result.stdout.splitlines():
        line = line.strip()
        if line.startswith(value_name):
            parts = line.split(None, 2)
            if len(parts) == 3:
                return {"type": parts[1], "data": parts[2]}
    return {"type": "unknown", "data": ""}


def run_schtasks_disable(task, dry_run=False):
    cmd = f'schtasks /Change /TN "{task}" /Disable'
    if dry_run:
        info(f"[DRY RUN] Would run: {cmd}")
        return True
    result = subprocess.run(cmd, capture_output=True, text=True, shell=True)
    return result.returncode == 0


# ─────────────────────────────────────────────
# SAFETY: RESTORE POINT
# ─────────────────────────────────────────────

def create_restore_point(dry_run):
    head("0. Creating System Restore Point")
    cmd = (
        'Checkpoint-Computer -Description "Pre-CleanupScript" '
        '-RestorePointType "MODIFY_SETTINGS"'
    )
    success, _, stderr = run_ps(cmd, dry_run)
    if dry_run:
        return
    if success:
        ok("Restore point created — you can roll back via 'rstrui.exe' if anything breaks")
    else:
        warn("Could not create restore point (System Restore may be disabled, "
             "or Windows only allows one checkpoint per 24h). Continuing anyway.")
        if stderr:
            warn(f"  Detail: {stderr[:150]}")
    log_change("safety", "restore_point", "Checkpoint-Computer", success)


# ─────────────────────────────────────────────
# SECTIONS
# ─────────────────────────────────────────────

def remove_appx(dry_run):
    head("1. Removing AppX Bloatware (installed + provisioned)")
    for display_name, pkg_id in APPX_BLOATWARE:
        info(f"Removing {display_name}...")

        # Remove installed packages for all users, and report honestly whether
        # anything actually matched instead of silently swallowing everything.
        cmd = (
            f'$pkgs = Get-AppxPackage -AllUsers "{pkg_id}"; '
            f'if ($pkgs) {{ '
            f'  $pkgs | Remove-AppxPackage -AllUsers -ErrorAction SilentlyContinue; '
            f'  Write-Output "MATCHED:$(@($pkgs).Count)" '
            f'}} else {{ Write-Output "NOTFOUND" }}'
        )
        success, stdout, stderr = run_ps(cmd, dry_run)

        if dry_run:
            log_change("appx", "remove", display_name, True)
            continue

        if not success:
            err(f"  {display_name}: PowerShell error: {stderr[:120]}")
            log_change("appx", "remove", display_name, False)
        elif stdout.startswith("NOTFOUND"):
            warn(f"  {display_name} — not installed (nothing to remove)")
            log_change("appx", "remove", display_name, False,
                       {"reason": "not_installed"})
        else:
            count = stdout.split(":")[-1] if ":" in stdout else "?"
            if stderr and "part of Windows" in stderr:
                warn(f"  {display_name} — matched {count} package(s), but Windows "
                     f"protects some of them (partial removal)")
                log_change("appx", "remove", display_name, True,
                           {"note": "partially_protected"})
            else:
                ok(f"  {display_name} — removed ({count} package(s))")
                log_change("appx", "remove", display_name, True)

        # Also remove the provisioned copy so it doesn't come back for new
        # user profiles or after feature updates.
        prov_cmd = (
            f'$prov = Get-AppxProvisionedPackage -Online | '
            f'Where-Object {{ $_.DisplayName -like "{pkg_id}" }}; '
            f'if ($prov) {{ '
            f'  $prov | Remove-AppxProvisionedPackage -Online -ErrorAction SilentlyContinue | Out-Null; '
            f'  Write-Output "MATCHED:$(@($prov).Count)" '
            f'}} else {{ Write-Output "NOTFOUND" }}'
        )
        p_success, p_stdout, _ = run_ps(prov_cmd, dry_run)
        if not dry_run and p_success and p_stdout.startswith("MATCHED"):
            ok(f"  {display_name} — provisioned package removed (won't return for new users)")
            log_change("appx", "remove_provisioned", display_name, True)


def disable_services(dry_run):
    head("2. Disabling Bloat/Telemetry Services")
    for svc_name, description in SERVICES_TO_DISABLE:
        info(f"Disabling: {description} ({svc_name})")
        stop_ok = run_sc(["stop", svc_name], dry_run)
        config_ok = run_sc(["config", svc_name, "start=", "disabled"], dry_run)
        if config_ok:
            if stop_ok:
                ok(f"  {svc_name} — stopped and disabled")
            else:
                ok(f"  {svc_name} — disabled (wasn't running, or will stop on reboot)")
        else:
            warn(f"  {svc_name} — not found or already disabled (safe to ignore)")
        log_change("service", "disable", svc_name, config_ok,
                   {"stopped_now": stop_ok})


def remove_startup_entries(dry_run):
    head("3. Removing Startup Entries (Registry)")
    warn("Note: this deletes the Run entries (not just disables them). "
         "Original values are saved to the change log so they can be restored. "
         "Some apps (e.g. Wallpaper Engine) will re-add themselves on next launch.")
    reg_paths = [
        r"HKCU\Software\Microsoft\Windows\CurrentVersion\Run",
        r"HKLM\Software\Microsoft\Windows\CurrentVersion\Run",
        r"HKLM\Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Run",
    ]
    for key_name in STARTUP_REGISTRY_KEYS:
        found = False
        for reg_path in reg_paths:
            if dry_run:
                info(f'[DRY RUN] Would check and delete "{key_name}" '
                     f'from {reg_path} if present')
                continue

            # Snapshot the current value first so the log is restorable.
            original = query_reg_value(reg_path, key_name)
            if original is None:
                continue  # not in this hive

            cmd = f'reg delete "{reg_path}" /v "{key_name}" /f'
            deleted = run_reg(cmd, dry_run)
            if deleted:
                ok(f"  Removed startup entry: {key_name}")
                log_change("startup", "remove", key_name, True, {
                    "registry_path": reg_path,
                    "original_type": original["type"],
                    "original_data": original["data"],
                })
                found = True
                break
            else:
                warn(f"  {key_name} — found in {reg_path} but delete failed")
                log_change("startup", "remove", key_name, False,
                           {"registry_path": reg_path})

        if not found and not dry_run:
            warn(f"  {key_name} — not in startup registry (may have been removed already)")
            log_change("startup", "remove", key_name, False,
                       {"reason": "not_found"})


def disable_telemetry(dry_run):
    head("4. Disabling Windows Telemetry & Scheduled Tasks")
    for task in TELEMETRY_TASKS:
        task_name = task.split("\\")[-1]
        info(f"Disabling task: {task_name}")
        success = run_schtasks_disable(task, dry_run)
        if success:
            ok(f"  {task_name} — disabled")
        else:
            warn(f"  {task_name} — not found or already disabled")
        log_change("scheduled_task", "disable", task_name, success)

    info("Setting AllowTelemetry registry value to minimum (0/1 depending on edition)...")
    cmd = (
        r'reg add "HKLM\SOFTWARE\Policies\Microsoft\Windows\DataCollection" '
        r'/v AllowTelemetry /t REG_DWORD /d 0 /f'
    )
    success = run_reg(cmd, dry_run)
    if success:
        ok("  AllowTelemetry set to 0 (Security/Enterprise minimum; Home/Pro may cap at 1)")
    else:
        warn("  Could not set AllowTelemetry (may require Enterprise/Education edition)")
    log_change("telemetry", "registry", "AllowTelemetry=0", success)

    info("Disabling advertising ID...")
    cmd = (
        r'reg add "HKCU\Software\Microsoft\Windows\CurrentVersion\AdvertisingInfo" '
        r'/v Enabled /t REG_DWORD /d 0 /f'
    )
    success = run_reg(cmd, dry_run)
    if success:
        ok("  Advertising ID disabled")
    else:
        warn("  Failed to disable advertising ID")
    log_change("telemetry", "registry", "AdvertisingInfo Enabled=0", success)

    info("Disabling tailored experiences with diagnostic data...")
    cmd = (
        r'reg add "HKCU\Software\Microsoft\Windows\CurrentVersion\Privacy" '
        r'/v TailoredExperiencesWithDiagnosticDataEnabled /t REG_DWORD /d 0 /f'
    )
    success = run_reg(cmd, dry_run)
    if success:
        ok("  Tailored experiences disabled")
    else:
        warn("  Failed to disable tailored experiences")
    log_change("telemetry", "registry",
               "TailoredExperiencesWithDiagnosticDataEnabled=0", success)


def disable_activity_history(dry_run):
    head("5. Disabling Activity History & Timeline")
    cmds = [
        r'reg add "HKLM\SOFTWARE\Policies\Microsoft\Windows\System" /v EnableActivityFeed /t REG_DWORD /d 0 /f',
        r'reg add "HKLM\SOFTWARE\Policies\Microsoft\Windows\System" /v PublishUserActivities /t REG_DWORD /d 0 /f',
        r'reg add "HKLM\SOFTWARE\Policies\Microsoft\Windows\System" /v UploadUserActivities /t REG_DWORD /d 0 /f',
    ]
    for cmd in cmds:
        value_name = cmd.split('/v')[1].split('/t')[0].strip()
        success = run_reg(cmd, dry_run)
        if success:
            ok(f"  Applied: {value_name}")
        else:
            warn(f"  Failed: {value_name}")
        log_change("activity_history", "registry", f"{value_name}=0", success)


def disable_ai_features(dry_run):
    head("6. Disabling AI Features (Copilot / Recall / Click-to-Do / Rewrite)")

    info("Hiding Copilot via policy...")
    cmd = (
        r'reg add "HKLM\SOFTWARE\Policies\Microsoft\Windows\WindowsCopilot" '
        r'/v TurnOffWindowsCopilot /t REG_DWORD /d 1 /f'
    )
    success = run_reg(cmd, dry_run)
    ok("  Copilot policy disabled") if success else warn("  Failed to set Copilot policy")
    log_change("ai", "registry", "TurnOffWindowsCopilot=1", success)

    info("Removing Copilot taskbar icon...")
    cmd = (
        r'reg add "HKCU\Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced" '
        r'/v ShowCopilotButton /t REG_DWORD /d 0 /f'
    )
    success = run_reg(cmd, dry_run)
    ok("  Copilot taskbar icon hidden") if success else warn("  Failed")
    log_change("ai", "registry", "ShowCopilotButton=0", success)

    info("Disabling Recall (Windows optional feature)...")
    cmd = 'DISM /Online /Disable-Feature /FeatureName:"Recall" /NoRestart'
    if dry_run:
        info(f"[DRY RUN] Would run: {cmd}")
    else:
        result = subprocess.run(cmd, capture_output=True, text=True, shell=True)
        recall_ok = result.returncode == 0
        if recall_ok:
            ok("  Recall feature disabled")
        else:
            warn("  Recall feature not present on this system (expected on non-Copilot+ PCs) or already off")
        log_change("ai", "dism", "Disable Recall feature", recall_ok)

    info("Disabling online speech recognition...")
    cmd = (
        r'reg add "HKCU\Software\Microsoft\Speech_OneCore\Settings\OnlineSpeechPrivacy" '
        r'/v HasAccepted /t REG_DWORD /d 0 /f'
    )
    success = run_reg(cmd, dry_run)
    ok("  Online speech recognition disabled") if success else warn("  Failed")
    log_change("ai", "registry", "OnlineSpeechPrivacy HasAccepted=0", success)

    info("Disabling inking & typing personalization...")
    ink_ok = run_reg(
        r'reg add "HKCU\Software\Microsoft\InputPersonalization" '
        r'/v RestrictImplicitInkCollection /t REG_DWORD /d 1 /f',
        dry_run
    )
    text_ok = run_reg(
        r'reg add "HKCU\Software\Microsoft\InputPersonalization" '
        r'/v RestrictImplicitTextCollection /t REG_DWORD /d 1 /f',
        dry_run
    )
    if ink_ok and text_ok:
        ok("  Inking/typing personalization disabled")
    elif ink_ok or text_ok:
        warn("  Only partially applied (one of two keys failed)")
    else:
        warn("  Failed")
    log_change("ai", "registry", "RestrictImplicitInkCollection=1", ink_ok)
    log_change("ai", "registry", "RestrictImplicitTextCollection=1", text_ok)

    info("Attempting to disable Recall snapshot scheduled tasks (names vary by build)...")
    for task in RECALL_TASKS:
        task_name = task.split("\\")[-1]
        success = run_schtasks_disable(task, dry_run)
        if success:
            ok(f"  {task_name} — disabled")
        else:
            warn(f"  {task_name} — not found on this build (safe to ignore)")
        log_change("ai", "scheduled_task_disable", task_name, success)

    warn("Note: some AI surfaces (e.g. Copilot in Office apps, Notepad/Paint AI hooks) "
         "aren't fully removable via registry/DISM alone. For a deeper purge, review a "
         "dedicated open-source tool like RemoveWindowsAI on GitHub — read its source "
         "before running, since it makes deeper servicing-store changes than this script does.")


def disable_search_and_bing(dry_run):
    head("7. Disabling Web Search Suggestions in Start Menu")
    cmd1 = (
        r'reg add "HKCU\Software\Microsoft\Windows\CurrentVersion\Search" '
        r'/v BingSearchEnabled /t REG_DWORD /d 0 /f'
    )
    success = run_reg(cmd1, dry_run)
    ok("  BingSearchEnabled = 0") if success else warn("  Failed")
    log_change("search", "registry", "BingSearchEnabled=0", success)

    cmd2 = (
        r'reg add "HKCU\Software\Policies\Microsoft\Windows\Explorer" '
        r'/v DisableSearchBoxSuggestions /t REG_DWORD /d 1 /f'
    )
    success = run_reg(cmd2, dry_run)
    ok("  DisableSearchBoxSuggestions = 1") if success else warn("  Failed")
    log_change("search", "registry", "DisableSearchBoxSuggestions=1", success)


def disable_onedrive(dry_run):
    head("8. Disabling OneDrive Sync Entirely (via policy)")
    warn("Note: this blocks ALL OneDrive file sync (the client greys out), "
         "not just the folder-backup nagging. Skip this section if you rely "
         "on OneDrive to sync any files.")
    cmd = (
        r'reg add "HKLM\SOFTWARE\Policies\Microsoft\Windows\OneDrive" '
        r'/v DisableFileSyncNGSC /t REG_DWORD /d 1 /f'
    )
    success = run_reg(cmd, dry_run)
    if success:
        ok("  OneDrive sync disabled via policy (uninstall separately via Settings > Apps if fully unwanted)")
    else:
        warn("  Failed to apply OneDrive policy (may require Pro/Enterprise for full effect)")
    log_change("onedrive", "registry", "DisableFileSyncNGSC=1", success)


def summary(dry_run):
    head("Complete")
    print(f"""
  {GREEN}All selected cleanup tasks have been run.{RESET}

  {BOLD}Recommended next steps:{RESET}
  {CYAN}1.{RESET} Uninstall McAfee via Settings → Apps
  {CYAN}2.{RESET} Uninstall myHP, HP Audio Switch, HP Media Network, HP Print Scan Doctor via Settings → Apps
  {CYAN}3.{RESET} Open Task Manager → Startup tab → disable anything still listed
  {CYAN}4.{RESET} If you want a deeper AI purge, review RemoveWindowsAI on GitHub (read the source first)
  {CYAN}5.{RESET} Restart your PC for all changes to take effect
""")
    if not dry_run:
        print(f"  A restore point was attempted at the start of this run (unless skipped).")
        print(f"  Every attempted change (and whether it succeeded) is logged in: {LOG_FILE}\n")


# ─────────────────────────────────────────────
# MAIN
# ─────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="Windows Cleanup Script (Extended)")
    parser.add_argument("--auto", action="store_true", help="Run all sections without prompting")
    parser.add_argument("--dry-run", action="store_true", help="Preview mode — no changes made")
    parser.add_argument("--no-restore-point", action="store_true",
                         help="Skip creating a system restore point before making changes")
    args = parser.parse_args()

    os.system("")  # enable ANSI colors on Windows terminals

    banner()

    if args.dry_run:
        print(f"  {YELLOW}DRY RUN MODE — no changes will be made{RESET}\n")

    if not is_admin() and not args.dry_run:
        print(f"  {RED}ERROR: Script must be run as Administrator.{RESET}")
        print(f"  Right-click your terminal and choose 'Run as administrator'.\n")
        sys.exit(1)

    # Restore point runs in dry-run too, so the preview covers the full flow.
    if not args.no_restore_point:
        if args.dry_run or ask("Create a system restore point before making changes? "
                               "(strongly recommended)", args.auto):
            create_restore_point(args.dry_run)
        else:
            warn("Skipped restore point — proceeding without a rollback safety net.")

    sections = [
        ("Remove AppX bloatware (Cortana, Xbox, Teams, Copilot, etc.)", lambda: remove_appx(args.dry_run)),
        ("Disable bloat/telemetry services",                            lambda: disable_services(args.dry_run)),
        ("Remove startup registry entries",                             lambda: remove_startup_entries(args.dry_run)),
        ("Disable Windows telemetry & scheduled tasks",                 lambda: disable_telemetry(args.dry_run)),
        ("Disable Activity History & Timeline",                         lambda: disable_activity_history(args.dry_run)),
        ("Disable AI features (Copilot / Recall / speech / inking)",    lambda: disable_ai_features(args.dry_run)),
        ("Disable Bing web search suggestions",                         lambda: disable_search_and_bing(args.dry_run)),
        ("Disable OneDrive sync entirely",                              lambda: disable_onedrive(args.dry_run)),
    ]

    for label, fn in sections:
        if ask(f"Run: {label}?", args.auto or args.dry_run):
            fn()
        else:
            warn(f"Skipped: {label}")

    summary(args.dry_run)
    save_log(args.dry_run)


if __name__ == "__main__":
    main()