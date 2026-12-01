"""GigSim simulated reply / hire rate on a fixed job set (the end metric).

    python -m evals.runners.gigsim_outcomes [--per-persona N]

Runs the bid graph, the eval harness approves every pending draft (standing in for the human),
then GigSim's simulated clients (hidden preferences) decide reply / interview / hire."""
import sys

from evals.runners.decision_eval import main

if __name__ == "__main__":
    main(["--outcomes", "--tag", "outcomes", *sys.argv[1:]])
