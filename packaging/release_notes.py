"""The release notes for a Classic version (TAG, for example classic-v3.42.162): the app's introduction, the
SHA-256 of the app's exe (inside TrainPlanningTools-portable.zip, renamed for the release afterwards) for IT
allow-listing and that version's own entry in the README version history, written to release_notes.md. Run by the
workflow from the folder holding README.md and TrainPlanningTools-portable.zip (the build job, and the release of
what a branch build made)."""
import hashlib
import os
import re
import zipfile

INTRO = ("Train Planning Tools Classic: the original window of Train Planning Tools, kept for anyone who prefers it. "
         "It has the same tools (Stock Tools, Stats Pack, Timing Tools and the Live View) and makes the same files "
         "as Train Planning Tools 4, which has the new window. No installation or admin rights needed.\n\n"
         "Download **TrainPlanningTools-classic-portable.zip**, unzip it and double-click TrainPlanningTools.exe in "
         "its Train Planning Tools folder. Keep the folder together: the app keeps its settings in a "
         "TrainPlanningTools-data folder beside it. A Classic copy's Help > Check for updates offers only Classic "
         "releases.")


def main() -> None:
    text = open("README.md", encoding="utf-8").read()
    version = re.sub(r"^(classic-)?[vV]", "", os.environ["TAG"])       # classic-v3.42.162 -> 3.42.162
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
