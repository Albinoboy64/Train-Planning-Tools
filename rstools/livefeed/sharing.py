"""Share what Live learns (Settings > Accounts and keys, off until the planner ticks it): once a day, while the app
is open, this PC's learned signalling meanings, placed track sections and signalling tables
(`shared.from_folder`, the same contents as the weekly file: no train describer message, no train, nothing of the
planner's) go to the `learned` release of a public repository the planner names, one file per PC
(`learned-home.json.gz`, `learned-work.json.gz`), replaced each day. The weekly signalling job
(packaging/signalling_weekly.py --contributions) reads every file there, checks each line as Live does
(`shared.from_data`), adds them to the week's file and keeps the last weeks' files for going back.

The key is the file exchange's (rstools/exchange.py), or one of its own given with it; it is sent only to GitHub."""
from __future__ import annotations

import os
import tempfile
import time
from typing import Callable, Optional

from rstools import exchange
from rstools.livefeed import shared
from rstools.naming import plural

TAG = "learned"
ABOUT = ("What Train Planning Tools' Live has learned of the train describer's signalling on the owner's PCs, one "
         "file per PC, replaced daily and added to the weekly signalling file. Contains Network Rail data, used under "
         "its data feeds licence, and signalling tables from the Open Rail Data wiki, CC BY-SA 4.0.")


def file_name(setup: exchange.Setup) -> str:
    return f"learned-{setup.side or 'pc'}.json.gz"


def problem(setup: exchange.Setup) -> str:
    """What stops sharing ('' when it can go)."""
    if not setup.share_learning:
        return "Share what Live trains learns is off."
    if not setup.learn_repo:
        return "Give the public repository to share what Live trains learns through."
    if not (setup.learn_token or setup.token):
        return "Give a GitHub key for sharing what Live trains learns (or set up the file exchange's)."
    return ""


def due(setup: exchange.Setup, today: str = "") -> bool:
    return not problem(setup) and setup.shared_on != (today or time.strftime("%Y-%m-%d"))


def share(setup: exchange.Setup, folder: str = "", client: Optional[exchange.Client] = None,
          say: Callable[[str], None] = lambda t: None) -> int:
    """This PC's learning put on the `learned` release in place of its last file: how many bits and sections it
    held (0 when there was nothing to share, and nothing was sent). Records the day in `setup` (the caller saves
    it). Raises ExchangeError."""
    wrong = problem(setup)
    if wrong:
        raise exchange.ExchangeError(wrong)
    from rstools.livefeed.model import store_dir
    got = shared.from_folder(folder or store_dir())
    setup.shared_on = time.strftime("%Y-%m-%d")
    if not got:
        say("Live trains has learned nothing to share yet.")
        return 0
    client = client or exchange.Client(exchange.check_repo(setup.learn_repo), setup.learn_token or setup.token,
                                       called="the learned signalling repository")
    box = client.inbox(TAG, ABOUT)
    name = file_name(setup)
    there, _etag = client.assets(box.id)
    old = [a for a in there or [] if a.name == name]
    tmp = os.path.join(tempfile.mkdtemp(prefix="tpt-learned-"), name)
    try:
        shared.save(got, tmp)
        for a in old:                         # (GitHub refuses a second file of the same name)
            client.delete(a)
        client.upload(box.id, tmp, name=name)
    finally:
        try:
            os.remove(tmp)
            os.rmdir(os.path.dirname(tmp))
        except OSError:
            pass
    say(f"Shared what Live trains learned: {plural(len(got.meanings), 'signalling bit')} and "
        f"{plural(len(got.sections), 'track section')}.")
    return len(got.meanings) + len(got.sections)
