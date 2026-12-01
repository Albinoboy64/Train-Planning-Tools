"""The release notes for a version (TAG, for example v3.42.48): the app's introduction, the exe's SHA-256 for IT
allow-listing and that version's own entry in the README version history, written to release_notes.md. Run by
the workflow from the folder holding README.md and dist/TrainPlanningTools.exe (the build job, and the release of
the exe a branch build made)."""
import hashlib
import os
import re

INTRO = ("Portable Windows app for GTR train planning: Stock Tools (compare Carriage Working Notices and "
         "platform workings, put day variants in order, make TRACS-RS style station working books and "
         "berthing charts, and add other operators' trains), Stats Pack (rolling stock stats packs, unit "
         "and capacity reports from an Attune XML and the TRENT unit diagram print), Timing Tools (GTR "
         "against Network Rail timetables, train prints and Attune train lists, and the Section 4 "
         "possession check) and a Live View to browse any comparison train by train. No installation or "
         "admin rights needed.\n\nDownload **TrainPlanningTools.exe** (or the zip, which also "
         "contains the README and TrainPlanningTools-cli.cmd for the command line) and double-click it. "
         "Already have 3.11.1 or later? Use Help > Check "
         "for updates. Copies of 3.11.0 or earlier cannot update themselves to this repository: "
         "download the exe once by hand and replace the old one (settings are kept).")


def main() -> None:
    text = open("README.md", encoding="utf-8").read()
    version = os.environ["TAG"].lstrip("vV")
    m = re.search(r"^\*\*" + re.escape(version) + r"\*\*[^\n]*\n(.*?)(?=^\*\*\d|^## |^Earlier versions|\Z)",
                  text, re.S | re.M)
    changes = m.group(1).strip() if m else "See the README for the version history."
    with open("dist/TrainPlanningTools.exe", "rb") as fh:
        digest = hashlib.sha256(fh.read()).hexdigest().upper()
    ident = (f"\n\n**For IT allow-listing:** TrainPlanningTools.exe SHA-256 `{digest}` (publisher "
             "'GTR Train Planning' in Properties > Details). Checksums of every file are in SHA256SUMS.txt, "
             "and TrainPlanningTools.cdx.json is the software bill of materials (CycloneDX).")
    with open("release_notes.md", "w", encoding="utf-8") as fh:
        fh.write(f"{INTRO}{ident}\n\n## What's new in {version}\n\n{changes}\n")


if __name__ == "__main__":
    main()
