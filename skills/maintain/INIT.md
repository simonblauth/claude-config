# Init

Write or revise the charter of one repo, in the format of [CHARTER-FORMAT.md](CHARTER-FORMAT.md). Read that file before step 2.

1. **Read the repo.** Its README, `AGENTS.md` and `CLAUDE.md`, its ADRs (`docs/adr/`, `docs/adrs/`, `docs/decisions/`), its CI workflows (on GitLab, `.gitlab-ci.yml` and the files it includes), the commands that test it. Read an existing `MAINTAINING.md` too: a revision keeps every entry the owner wrote. Before you run a repo command, read what it writes, and run it only with every output and config root pointed at a scratch directory.
2. **Draft every section from what you read.** Each entry states one fact, and you have read the file or the command output it rests on. Draft the sections whose source is the owner's words from the repo's docs as well, and add one `Open` entry naming those sections as unconfirmed, with the interim rule that they bind until the owner answers. `Autonomy` is the exception: it is `shadow` until the owner says `merge`. Any other decision the draft surfaces goes under `Open` with an interim rule, and the interim rule takes the cautious side.
3. **Ask the owner.** Put the `Open` entries to the owner in one round, each with the options and your recommendation, using the question tool when the session has one. Ask for the direction and the guarantees even when the repo's docs seem to state them: the owner confirms those in their own words. With no owner present, leave the entries under `Open`.
4. **Write `MAINTAINING.md`** on a new branch of the repo, named `maintaining-charter`, leave it uncommitted, and print the file in your reply. Committing it and opening the pull request is a fresh ask. A charter reaches the default branch only through the owner.

**Done when** every section of the format is filled or says `none`, every remaining `Open` entry has an interim rule, and the file is within the format's length.
