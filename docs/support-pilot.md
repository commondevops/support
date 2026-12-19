# Support pilot deployment checklist

This branch stages the publisher and support command components. Merging it does not install a Discord bot. Keep automatic publication disabled until the worker isolation check passes.

## Local verification

Run in a disposable Python 3.12 environment. Tests use simulated API responses and no live credentials.

```sh
python -m pip install discord.py==2.7.1 PyYAML
python -m unittest discover -s tests -v
```

## Before enabling the pilot

1. Inspect the running gateway and all scheduled and manual intake paths. Exclude commondevops/support from the general worker, including issue aliases on other boards. Exclude the forum and its threads from general message handling. Keep unrelated queues and conversations intact.
2. Verify the existing Admin role by numeric ID. Check the bot can view the intended forum, read thread history and send replies. Verify the forum is the intended public destination. Configure Scope with the server ID, forum ID, existing Admin role ID, publisher webhook ID and a local stop-file path. Never pass the publisher webhook token to the gateway.
3. Create one Support instance on the existing Discord client with a durable SQLite path in an owner-only directory. Add support.group() to the guild command tree. Check for an existing /hermes group first and preserve unrelated commands. The existing gateway must register and sync the group. No second bot process is required.
4. Bind one Pilot to one designated test issue and a GitHub adapter with a short-lived token provider scoped to this repository. Use the minimum issue permissions required for commenting. Never give the token to the investigator. The investigator callback must accept public issue evidence only and return a plain-text draft with observations, uncertainty, suggested priority and one next step. Run it in an isolated, tool-free session with no private context. This callback and the integration with the live scheduler are deployment work.
5. Invoke Pilot.run() through one local consumer. It checks active delegation before reading the issue. Review the staged text privately. For this pilot only, a trusted local reviewer supplies the exact draft as approved_report on a second run. Never populate approval from public messages or model output automatically. A draft may be stale after edits. Review current evidence before releasing it.

## Publication

The default path retains manual discord-publish labeling. Set the Actions variable DISCORD_AUTO_PUBLISH to true to publish newly opened issues automatically after isolation testing. No historical backfill runs. A ten-minute window holds automatic deliveries after five recent publisher receipts or when the comment scan saturates. Review held issues manually. The label path remains available to repository triagers and must never delegate Hermes work.

The existing DISCORD_FORUM_WEBHOOK secret stays in Actions. DISCORD_FORUM_TAG_ID is optional. Set DISCORD_PUBLISH_DISABLED to true to stop new publication jobs. Inspect any running job separately. For uncertain delivery, inspect both systems before clearing a pending receipt.

## Admin controls and review

Use /hermes assign inside a linked ticket. Verify /hermes status and /hermes summarize return private responses. A second current Admin can pause, resume or cancel. A completed or cancelled ticket cannot restart in this pilot. Test role removal, a wrong forum and a repeated assignment. Confirm exactly one report comment and one reply. Use a fresh approved ticket and leave the closed integration test untouched.

Create the configured stop file to block new commands and worker checks. Stop the consumer before reconciling uncertain writes. Look up the ticket's pending field and check GitHub and the Discord thread. Record the existing remote ID before releasing a confirmed delivery. Leave uncertain writes on hold. Preserve the database across restarts. A request already accepted by a remote API cannot be withdrawn by a local switch.

## Outstanding live checks

Verify the archived intake assumptions against the installed version, permission scopes, public issue mapping, command routing, model isolation, private review and restart behavior. Confirm no automation responds to a public mention. Only then expand beyond the single-ticket pilot.
