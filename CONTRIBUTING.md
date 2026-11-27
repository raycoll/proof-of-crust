# Contributing

Describe the behavior a presenter or reader can reproduce. Update the architecture diagram and tests when a door, issuer or receipt changes. Record durable design choices in [Design decisions](docs/DECISIONS.md).

## Disclosure gate

Every file in a public repository can be downloaded, including earlier editions that the Pages site omits. Review the release locally before pushing it.

1. Run `git status --short` and stage the intended versions by path. Run `scripts/disclosure` and `python3 tests/pages.py`. The first command checks the staged inventory, text patterns and media digests. The second builds the staged site and checks that the published connection records mask the NLB, listener, addresses and certificate ARN. To run the disclosure check on commit, use `git config --local core.hooksPath .githooks`.
2. Read the staged diff and inspect the full tree with `git ls-tree -r TREE` and `git show TREE:path`. Include source comments, HTML comments, embedded JSON, CLI help, lockfile registry URLs and workflow files. Check that design explanations rely on public sources and that commands use reproducible examples. Keep generated keys, raw captures, signed download URLs and private preview addresses outside the release.
3. Inspect changed artwork at full size, read each PDF page and play recordings with sound. Check embedded author, location, attachment and editor metadata before updating a media digest. Confirm the intended license and credits for code and artwork. Review issue text, release notes and attachments separately if publishing them.
4. Once the maintainer approves the tree ID, export that tree. For the first public release, initialize a fresh repository from the archive contents. Before the first push, compare `git rev-parse 'HEAD^{tree}'` with the approved ID and use `git rev-list --count HEAD` to confirm one commit. Read `git show -s --format=fuller HEAD` to verify both names and emails, the message and any trailers. Confirm the destination and the branch and tags included in the push.

```bash
scripts/disclosure
# Substitute the exact tree ID you inspected.
scripts/disclosure export REVIEWED_TREE ../proof-of-crust-public.tar
```

Generate working credentials locally for each run. Repeat the review whenever the release tree changes.

## Publish the walkthrough

In the personal GitHub repository, select **Settings → Pages → Source → GitHub Actions**. From **Actions → Publish walkthrough**, run the workflow on the reviewed default branch. Its build packages the deck, its illustrations and the plain-text local walkthrough. The deployment reports the site URL. A slide’s fragment, such as `#cookie-courier`, opens that slide directly.

To preview the same site locally, stage the intended files and run the following commands. Open the printed server address followed by `/proof-of-crust/`.

```bash
site_preview=$(mktemp -d)
scripts/build-pages "$site_preview/proof-of-crust"
python3 -m http.server 8000 --bind 127.0.0.1 --directory "$site_preview"
```
