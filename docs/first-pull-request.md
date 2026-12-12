# Your first pull request

A pull request (PR) asks the Video-Code team to review a change you made. For this documentation example, all you need is a GitHub account and a browser.

## 1. Pick one issue and claim it

Sign in to GitHub. Open the [starter issues](https://github.com/anpawo/video-code/issues?q=is%3Aissue%20label%3Agood-first-issue%20created%3A2026-12-12) and try [issue #480](https://github.com/anpawo/video-code/issues/480), the Square example. Check the status, assignee, comments and linked PRs. If the issue is closed or someone has started, pick another open task. Use its number, file and checks throughout. For a Python test, follow the setup and test command in that issue.

Leave a comment such as “I’d like to work on this. I’ll check the Square example against the Python constructor.” Read **What** and **How** before editing.

## 2. Make your own copy

Open [Video-Code](https://github.com/anpawo/video-code) and click **Fork**. Choose your account as the owner, keep the name **video-code** and click **Create fork**. This copy is your fork. If you already have one, open it and use **Sync fork** on **main** if it is behind.

## 3. Create a branch for this change

In your fork, click **main** above the files, then **View all branches** and **New branch**. Choose **main** as the source, name the branch `docs/480-square` and click **Create new branch**. Open that branch. It keeps this change separate from other work.

## 4. Edit and check the file

On your branch, open **docs**, then **FEATURES.md**. Click the pencil. Find the Square row and use the constructor and test linked in #480 to write your example. Click **Preview**. Check the keyword and make sure the table still has three columns.

Choose **Commit changes** to save a snapshot. Use a short message like the one below. Select the current branch, **docs/480-square**, and confirm. Include the issue number in every commit.

**Example commit message**

```text
docs: correct the Square keyword in the shape table (#480)
```

## 5. Compare your branch with Video-Code

Open [compare changes](https://github.com/anpawo/video-code/compare) and select **compare across forks** if needed. Send your changes from your fork to the original project.

| Field | Selection |
| --- | --- |
| Base repository | `anpawo/video-code` |
| base | `main` |
| Head fork | Your copy of `video-code` |
| compare | `docs/480-square` |

Check the highlighted changes. You should see just the Square row. If nothing appears, check the selected branch and your saved commit. Choose **Create pull request** to open the form.

## 6. Write the title and description

Name the change in the title. In the description, explain why it matters and how you checked it. `Closes #480` links the issue and closes it on merge into main.

**Example for #480**

Use the first line as the title and the rest as the description. Report only checks you performed.

```text
Docs: correct the Square keyword in the shape table

The table used a different keyword from the Python constructor.
I corrected the row and added a short example with a named argument.
I compared it with the shape test and saw all three columns in Preview.
Closes #480
```

**Template**

Replace the bracketed text and use your issue number in place of `N`.

```text
[Area]: [what changed]

- [What was confusing or broken?]
- [What did you edit?]
- [What did you try and what happened?]

Closes #N
```

## 7. Submit and respond to review

Click **Create pull request** to submit. Watch for comments and failed checks. For revisions, repeat step 4 on the same branch and reply to the reviewer. Your PR updates automatically. If you get stuck, ask for help on the PR.

## More help

- [Video-Code contribution guide](https://github.com/anpawo/video-code/blob/main/CONTRIBUTING.md#your-first-contribution)
- [Fork a repository](https://docs.github.com/en/pull-requests/how-tos/work-with-forks/fork-a-repo)
- [Manage branches](https://docs.github.com/en/pull-requests/how-tos/commit-changes/managing-branches-within-your-repository)
- [Edit files](https://docs.github.com/en/repositories/working-with-files/managing-files/editing-files)
- [Create a pull request from a fork](https://docs.github.com/en/pull-requests/how-tos/create-pull-requests/creating-a-pull-request-from-a-fork)
