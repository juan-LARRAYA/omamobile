<!-- SPDX-License-Identifier: MIT -->
# How we review pull requests

For maintainers. A coding agent reads the code and drafts the review; a
maintainer checks it, decides, and posts it under their own name. These are the
parts:

| Part | What it does |
| --- | --- |
| [`omamobile-reviewer`](../../.claude/agents/omamobile-reviewer.md) | The agent that reviews one PR or a few related ones. It posts nothing. |
| [Review lessons](LESSONS.md) | What earlier reviews taught us. The agent reads them before every review. |
| [`review-round`](../../.claude/skills/review-round/SKILL.md) | The skill that runs many reviews at once, and posts and merges when you say so. |
| `tools/review-round` | The steps behind the skill. You can also run them by hand. |
| `tools/pr-check`, `tools/kernel-pr-check` | The checks CI runs too. |

## Set up

1. Install [Claude Code](https://claude.com/claude-code) and the
   [GitHub CLI](https://cli.github.com), and sign in to both.
2. Let `gh` read the maintainers team: `gh auth refresh -s read:org`.
3. Clone this repository and start `claude` in it. The agent and the skill are
   found by themselves.
4. For kernel PRs you also need the kernel tree in `~/omamobile-kernel/linux`,
   with a remote called `github` for omamobile/linux-omamobile, Docker with the
   project's build image, and the toolchain from `tools/fetch-toolchain`
   (CONTRIBUTING.md sections 2 and 4). Without them, leave the kernel builds to
   CI and say so in the review.

The rest is plain Markdown and a script, so another coding agent can follow it.

## One pull request

> Use the omamobile-reviewer agent to review PR 1551.

Start here. You get a verdict, the problems with evidence, and a draft comment.
Check the main findings in the code, change the draft until you would sign it,
and post it.

## A round

Type `/review-round`, or ask for a review round. It

1. lists the open PRs, in all our repositories, that changed since a maintainer's
   last review;
2. shares them out among several agents;
3. checks what they found, and gives you one list: what can merge, what needs
   changes, and which decisions are yours;
4. posts, pushes small fixes, merges and approves CI runs only after you say yes.

Before anything is posted, `tools/review-round` checks that the PR has no new
commits or comments since it was read. A PR merges only with a maintainer's
approval on its exact head, and with green CI. In the app repositories, which
have no CI, it asks you to run their own checks first.

A round is heavy: each agent can use a few hundred thousand tokens. The files
stay on your machine, in `.worktrees/rN/`, which git ignores.

## With more than one maintainer

- **Say who takes what** before you start, so nobody gets two reviews. A PR drops
  off everyone's list once any maintainer has reviewed it.
- **Your own PRs** need another maintainer. GitHub doesn't let you approve them,
  and the list shows them as unreviewed until someone else has.
- **Files with an owner** ([CODEOWNERS](../../.github/CODEOWNERS)) need that
  owner's approval.
- **Open decisions:** never promise a contributor something the maintainers
  haven't decided. Write "I lean towards X and will confirm", then settle it.
- **Phones:** a review never touches one. Write the exact test, and let the
  phone's owner run it.

## When a review was wrong

Say so on the PR, and add the lesson. Every review ends with candidate lessons;
the ones a maintainer confirms go into [`lessons/`](lessons/) in a
`docs/review: ...` pull request, so the next review knows them.
