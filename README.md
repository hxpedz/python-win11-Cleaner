# Python Win11 Cleaner

A Windows 11 cleaner for deleting junk files. Runs in the terminal, written in Python.

![Win11 Cleaner window](screenshot.png)

## Features

- Clear temp folders, prefetch, thumbnails, crash dumps and Windows Update downloads
- Clear browser, Discord, Teams, Spotify, Steam, FiveM, Java and GPU shader caches
- Delete empty folders
- Find folders left behind by apps that are no longer installed
- Empty the Recycle Bin, flush DNS, clear event logs
- Find large files and show a storage report
- Run all safe cleaners at once

## Run

Needs Windows 11 and Python 3.9 or newer.

```powershell
python cleaner.py
```

Or double-click `run.bat`. No extra packages are needed. `python installer.py` installs anything listed in `requirements.txt`.

Options marked `*` need administrator rights: pick **Restart as admin** first.

## Be careful

This tool deletes files, and most deletions cannot be undone. The leftover app folder finder is a guess, so check each folder before you pick it. Picked folders go to the Recycle Bin.
