# Windows Bloatware Cleaner

A Python script that debloats Windows: removes preinstalled AppX junk, disables OEM/telemetry services and scheduled tasks, turns off AI features (Copilot, Recall, online speech, inking/typing personalization), kills Bing search suggestions in the Start menu, and disables OneDrive sync.

Written for an HP/OMEN machine, but most sections apply to any Windows 10/11 install. Review the config lists at the top of `cleanup.py` and adjust for your hardware before running.

## Usage

Run from an **elevated** (Administrator) terminal:

```
python cleanup.py             # Interactive — asks before each section
python cleanup.py --auto      # Runs everything without prompting
python cleanup.py --dry-run   # Preview only, no changes made
python cleanup.py --no-restore-point   # Skip the restore point step
```

## What it does

1. Removes AppX bloatware (Cortana, Xbox, Teams, Copilot, Skype, etc.) — installed **and** provisioned copies, so they don't come back
2. Disables OEM/telemetry services (HP analytics, PunkBuster leftovers, etc.)
3. Removes startup registry entries (originals saved to the log)
4. Disables Windows telemetry, advertising ID, and related scheduled tasks
5. Disables Activity History / Timeline
6. Disables AI features — Copilot, Recall, online speech recognition, inking/typing personalization
7. Disables Bing web search suggestions in the Start menu
8. Disables OneDrive sync entirely (**skip this section if you use OneDrive**)

## Safety

- Offers to create a **System Restore point** before making changes (roll back via `rstrui.exe`)
- `--dry-run` shows every command it would run without touching anything
- Every attempted change and whether it succeeded is logged to `cleanup_log.json`; deleted startup entries include their original values so they can be restored by hand
- Interactive mode lets you skip any section

## Requirements

- Windows 10/11
- Python 3.8+
- Administrator privileges

## Disclaimer

This modifies system services, registry keys, and installed packages. Read the source and understand what each section does before running it. Use at your own risk.