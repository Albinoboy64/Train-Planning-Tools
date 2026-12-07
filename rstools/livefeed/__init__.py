"""Network Rail's live data feeds (the open data platform): trains where they are now, from the train describer (TD:
each train's headcode stepping from signal berth to signal berth) and train movements (TRUST: each train's actual
times at each place, and so its lateness). Read only when Live is switched on, with the planner's own account; nothing
here is loaded when the app starts."""
