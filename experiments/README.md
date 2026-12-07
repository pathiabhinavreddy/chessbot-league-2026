# Experimental candidates, not recommended submissions

These snapshots preserve the exact candidate implementations used for the
head-to-head and screening experiments. Labels such as `final` are experiment
stage names, not a recommendation to submit that file. See REPORT.txt and the
JSONL/PGN files under reports/ for their measured results.

The more extensive search/evaluation changes failed to demonstrate an improvement
over the original bots in these short comparisons. The selected submission files
are in the top-level clockwork/ and challenger/ folders, not this directory.

The reinforcement-learning ablations compared learned and manual weights within
the earlier v2 architecture, before its timing reserve was enlarged. Those small
ablations favoured the learned weights, but the entire v2 architecture still
underperformed the original bots. Thus these results do not prove that TD learning
itself caused the regression, nor that simply training longer will fix it.
