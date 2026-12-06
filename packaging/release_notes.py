"""The release notes for a version (TAG, for example v3.42.48): the app's introduction, the SHA-256 of the app's
exe (inside TrainPlanningTools-portable.zip) for IT allow-listing and that version's own entry in the README version
history, written to release_notes.md. Run by the workflow from the folder holding README.md and
TrainPlanningTools-portable.zip (the build job, and the release of what a branch build made)."""
import hashlib
import os
import re
import zipfile

INTRO = ("Portable Windows app for GTR train planning: Stock Tools (compare Carriage Working Notices and "
         "platform workings, put day variants in order, make TRACS-RS style station working books and "
         "berthing charts, and add other operators' trains), Stats Pack (rolling stock stats packs, unit "
         "and capacity reports from an Attune XML and the TRENT unit diagram print), Timing Tools (GTR "
         "against Network Rail timetables, train prints and Attune train lists, and the Section 4 "
         "possession check) and a Live View to browse any comparison train by train. No installation or "
         "admin rights needed.\n\nDownload **TrainPlanningTools-portable.zip**, unzip it and double-click "
         "TrainPlanningTools.exe in its Train Planning Tools folder. Keep the folder together: the app keeps its "
         "settings in a TrainPlanningTools-data folder beside it. Already have 3.11.1 or later? Use Help > Check "
         "for updates: a copy from before 3.42.143 (one file) moves itself to the folder app and keeps its "
         "settings. That is what TrainPlanningTools.exe on its own is for: run in a folder, it sets the app up "
         "there. Copies of 3.11.0 or earlier cannot update themselves to this repository: download the zip once "
         "by hand and unzip it over the old copy's folder (settings are kept).")


def main() -> None:
    text = open("README.md", encoding="utf-8").read()
    version = os.environ["TAG"].lstrip("vV")
    m = re.search(r"^\*\*" + re.escape(version) + r"\*\*[^\n]*\n(.*?)(?=^\*\*\d|^## |^Earlier versions|\Z)",
                  text, re.S | re.M)
    changes = m.group(1).strip() if m else "See the README for the version history."
    with zipfile.ZipFile("TrainPlanningTools-portable.zip") as z:
        digest = hashlib.sha256(z.read("Train Planning Tools/TrainPlanningTools.exe")).hexdigest().upper()
    ident = (f"\n\n**For IT allow-listing:** TrainPlanningTools.exe (in the zip) SHA-256 `{digest}` (publisher "
             "'GTR Train Planning' in Properties > Details). Checksums of every file are in SHA256SUMS.txt, "
             "and TrainPlanningTools.cdx.json is the software bill of materials (CycloneDX).")
    with open("release_notes.md", "w", encoding="utf-8") as fh:
        fh.write(f"{INTRO}{ident}\n\n## What's new in {version}\n\n{changes}\n")


if __name__ == "__main__":
    main()
