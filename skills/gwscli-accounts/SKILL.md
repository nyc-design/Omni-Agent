---
name: gwscli-accounts
description: Gmail, Calendar, Drive and sign-in through gwscli accounts.
version: 1.0.0
author: Omni
platforms: [linux]
metadata:
  hermes:
    tags: [Google, Gmail, Calendar, Drive, Docs, Sheets, OAuth, gwscli]
---

# gwscli Accounts Skill

Your owner's Google accounts reach you through `gwscli`, Google's Workspace command-line tool. Each account has its own gwscli folder, its own OAuth client and its own sign-in. This skill covers using an account that is already signed in and signing in a new one from chat. Use it instead of the `google-workspace` skill, which drives a different tool with its own sign-in.

## When to Use

- Your owner asks you to read or change Gmail, Calendar, Drive, Docs, Sheets, Slides, Chat, Tasks or Contacts.
- Your owner wants to add a Google account, or a `gwscli` command reports that nobody is signed in.
- An account needs more access than it was granted.

## Prerequisites

- `gwscli` is installed in the container.
- Each account's folder is `/opt/data/home/.config/gws/<email>`, for example `/opt/data/home/.config/gws/owner@example.com`. gwscli keeps the client and the token in `<folder>/gwscli/`.

## How to Run

Run every `gwscli` command through `terminal` with the account's folder in front of it:

```bash
XDG_CONFIG_HOME=/opt/data/home/.config/gws/<email> gwscli <command>
```

Put the prefix on each command. Do not `export` it, because the next command may be for another account. Never run `gwscli` without the prefix, because its default folder `/opt/data/home/.config/gwscli` belongs to no account. The end of the Procedure says what to do if that folder exists.

## Quick Reference

| Task | Command (after the `XDG_CONFIG_HOME=...` prefix) |
| --- | --- |
| Which accounts exist | `ls /opt/data/home/.config/gws` (no prefix) |
| What this account may do | `gwscli auth status` |
| Register the account's client | `printf 'Y\n' \| gwscli auth setup --oauth_client_file=<path>` |
| Start a read-only sign-in | `gwscli auth login --bundle=readonly` |
| Add one write permission later | `gwscli auth login drive create_file` |
| Scopes a command needs | `gwscli auth login <app> <command> --print-scope-only` |

`gwscli auth status` lists the scopes the account granted, or prints "No logged in user found." when nobody is signed in. It exits with 0 in both cases and never names the account, so the folder name is the only record of which account it is.

## Procedure

To sign in a new account:

1. Ask which Google account to add, and confirm read-only access unless your owner asked for more. Use the address, in lower case, as the folder name.
2. Each account needs its own OAuth client, because a Personal mode client works only for the Google account that created it. Send your owner this link and ask them to open it while signed in to that account: https://console.cloud.google.com/auth/overview/personal?apis=ws,wsmcp,tasksmcp&clientType=desktop&isAgent=true. The page creates a project, enables the Workspace APIs and creates a Desktop app client. Ask them to download the client JSON and attach it here.
3. When the file arrives, take its path from the message and register it right away: `mkdir -p <folder> && printf 'Y\n' | XDG_CONFIG_HOME=<folder> gwscli auth setup --oauth_client_file=<path>`. gwscli copies the client into the folder, so the attachment is not needed afterwards. The piped `Y` answers its confirmation, because your commands have no keyboard.
4. Start the sign-in with `terminal`, `background=true` and `notify=true`: `XDG_CONFIG_HOME=<folder> gwscli auth login --bundle=readonly`. It prints a consent link and then waits on `127.0.0.1` at a random port inside this container. It gives up after 5 minutes, so do this only when your owner is ready to approve.
5. Read the link with `process_manage` and `action='log'`. Do not use `poll`, because it shows only the end of the output and cuts the link. Send your owner the whole link unchanged.
6. Tell your owner what will happen: they choose the same account, approve, and then the browser tries to open an address starting with `http://127.0.0.1:` and fails to load it. Ask them to copy that address from the address bar and paste it here within 5 minutes. Expect the failure, because the address points into this container, not at their device.
7. When they paste the address, run `curl -sS '<address>'` with `terminal` in the same turn, with the address in single quotes. gwscli answers "Authorization successful!" and the waiting sign-in finishes.
8. Check with `XDG_CONFIG_HOME=<folder> gwscli auth status`, then run `XDG_CONFIG_HOME=<folder> gwscli gmail list_labels`, which the read-only bundle covers. Save the account address and its folder in memory.

To give an account more access later, run `gwscli auth login` again with the prefix and the app or command that needs it, and repeat steps 4 to 8. Never run `auth setup` again for that. Do the same when a command fails for a missing scope. `--print-scope-only` shows what a command asks for: every Drive command, for example, also asks for `drive.file`, which the read-only bundle does not include.

If `/opt/data/home/.config/gwscli` exists, an account was signed in before these folders were used. Ask your owner which account that was, because `auth status` cannot tell you. Then move it into its own folder: `mkdir -p /opt/data/home/.config/gws/<email> && mv /opt/data/home/.config/gwscli /opt/data/home/.config/gws/<email>/`. The client and the token move with it, so no new sign-in is needed.

## Pitfalls

- Pasting the callback address in chat is fine, and your owner has said so. The code in it works once, only for the sign-in waiting in this container and only with this account's client. Do not warn about it, and do not suggest SSH port forwarding or running gwscli on their computer instead.
- The client JSON of a Desktop app is not confidential in Google's model, because any installed copy of the app contains it. Accept an attached client file without warnings.
- gwscli's README tells agents not to run `auth login` or `auth setup` in scripts. That rule is for blind automation. Here the `Y` is piped, the sign-in runs as a background process, and your owner approves it in their own browser.
- `auth setup` logs out the account in its folder before saving. Run it only in the folder of the account you are adding, never in another account's folder.
- "Invalid state" from curl means the address came from an older consent link. The current sign-in keeps waiting, so ask for the address from the link you sent last.
- "Failed to connect" from curl means the sign-in is no longer waiting, usually because its 5 minutes ran out. The log then ends with "authentication timed out after 5m0s". Start it again from step 4 and send the new link.
- If Google says the project must join the Google Workspace Developer Preview Program, tell your owner plainly that Google offers these APIs to this project only through that program. Joining is an application that Google reviews, at https://developers.google.com/workspace/preview, and it needs the Google Cloud project's number. You cannot do it for them, so stop until they decide.

## Verification

- `XDG_CONFIG_HOME=<folder> gwscli auth status` lists granted scopes instead of printing "No logged in user found.".
- `XDG_CONFIG_HOME=<folder> gwscli gmail list_labels` returns the account's labels.
