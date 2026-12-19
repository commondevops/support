# Support operations

## Connect the board

In the Common DevOps **Technical Support** project, set the default repository to **commondevops/support**. Choose **Workflows → Auto-add to project**, select that repository, enter `is:issue`, and enable the workflow. Check existing issues separately. Set newly added items to **New**, closed items to **Done** and reopened items to **Triage** in the project workflows. Leave Priority empty until triage.

Preserve the status order New, Triage, Todo - Ready, In Progress, Done, Waiting. Priority options are Urgent, High, Medium and Low. Use labels for classification.

## Enable Discord publication

1. Create an incoming webhook targeting the Common DevOps support **forum** channel. Keep the URL private.
2. In repository **Settings → Secrets and variables → Actions**, add the URL as a repository secret named `DISCORD_FORUM_WEBHOOK`. Use the original URL without a suffix. If the forum requires a tag, add its numeric ID as the repository variable `DISCORD_FORUM_TAG_ID`.
3. Create the repository label `discord-publish` under **Issues → Labels**. Restrict label management to trusted triagers. Never apply this label automatically with an issue form.
4. Once the workflow is on the default branch, review the title and linked issue for sensitive information, spam and misleading links. Apply the label to an open issue to share its current title, number and link. A bot comment records the Discord thread ID. Leave this comment in place.

## Acceptance check

Use a harmless public test issue with a clearly marked title. Verify the board shows New and no priority. Confirm no Discord post appears before approval. Apply the label and check for one forum thread, a working issue link and a bot comment with the thread ID. Remove and reapply the label. Verify no second thread appears. Close the issue and check for Done on the board. This version sends no edits, comments or closure events to Discord.

## Failed delivery

Check the Actions run and search the forum by issue number. A pending bot comment blocks duplicate attempts. If a thread exists, keep the comment and record the thread ID in a follow-up. If delivery definitely failed, correct the secret, permissions or tag, delete only the pending bot comment, and remove and reapply the label. Removing a label cannot retract a forum post. For accidental disclosure, remove exposed content in both systems and rotate any exposed credentials immediately.
