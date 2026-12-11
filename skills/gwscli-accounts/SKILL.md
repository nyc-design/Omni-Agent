---
name: gwscli-accounts
description: Gmail, Calendar, Drive and sign-in through gwscli accounts.
version: 2.1.0
author: Omni
platforms: [linux]
metadata:
  hermes:
    tags: [Google, Gmail, Calendar, Drive, Docs, Sheets, OAuth, gwscli]
---

# gwscli Accounts Skill

Your owner's Google accounts reach you through `gwscli`, Google's Workspace command-line tool. Each account has its own gwscli folder, chosen with `XDG_CONFIG_HOME`. This skill covers using an account, giving it more access, and adding a new account. Use it instead of the `google-workspace` skill, which drives a different tool.

## The rule that matters most

`gwscli auth login` waits up to 5 minutes for your owner to approve in a browser. Never run it in the foreground. In the foreground the consent link stays inside your tool output, your owner never sees it, and their next message stops the command. Always start it with `terminal` and `background=true`, send the link in a reply, and end the turn.

## Accounts and folders

| Account | Prefix for every gwscli command |
| --- | --- |
| Personal (home) | `XDG_CONFIG_HOME=/opt/data/home/.config` |
| Work | `XDG_CONFIG_HOME=/opt/data/gmail-accounts/work/.config` |

The addresses of both accounts are in your memory. gwscli keeps each account's client and token in `<XDG_CONFIG_HOME>/gwscli/`. Both folders already hold a working sign-in, so never move them, never run `auth setup` in them, and never run `auth logout` or `auth reset`.

Put the prefix in front of each command, for example `XDG_CONFIG_HOME=/opt/data/gmail-accounts/work/.config gwscli gmail search_threads`. Set it for the personal account too, and do not `export` it.

## Command names

A command is `gwscli <service> <command>`. The services are `calendar`, `chat`, `docs`, `drive`, `gmail`, `people`, `sheets`, `slides` and `tasks`. Names such as `documents` or `spreadsheets` do not exist. List a service's commands with `gwscli <service> --help`.

- Read a document: `gwscli docs read_doc`. Edit one: `gwscli docs update_doc`.
- Add rows to a sheet: `gwscli sheets append_values`. Set cells: `gwscli sheets update_values`.
- The scopes a command needs: `gwscli auth login docs update_doc --print-scope-only`. The flag belongs to `auth login` only, so `gwscli docs update_doc --print-scope-only` fails.
- What an account may do now: `gwscli auth status`. It lists the granted scopes, or prints "No logged in user found.". It never names the account.

## Giving an account more access

Use this when a command fails for a missing scope, or when your owner asks for write access. Sign in for the exact commands that need it. For example, `docs update_doc` adds Docs editing, and `docs update_doc` together with `sheets append_values` adds both. The new scopes are added to the account's existing ones.

### Turn 1: start the sign-in, send the link, end the turn

Make these tool calls exactly, in this order. Change only the folder and the commands after `auth login`.

1. Stop any sign-in that is still waiting. Call `process_manage` with:

   ```json
   {"action": "list"}
   ```

   For each running `gwscli auth login` in the list, call `process_manage` with:

   ```json
   {"action": "kill", "session_id": "<its session_id>"}
   ```

2. Start the sign-in. Call `terminal` with exactly these three arguments, for example for Docs editing on the personal account:

   ```json
   {"command": "XDG_CONFIG_HOME=/opt/data/home/.config gwscli auth login docs update_doc", "background": true, "persist_on_release": true}
   ```

   Do not add `notify`, `timeout` or `heartbeat`. `persist_on_release` keeps the sign-in alive while you wait for your owner, and `notify` would start an extra turn when it ends. The call returns at once with a `session_id`.
3. Give gwscli a moment to print the link, then read the whole output. Call `process_manage` with:

   ```json
   {"action": "wait", "session_id": "<the session_id>", "timeout": 5}
   ```

   Then call `process_manage` with:

   ```json
   {"action": "log", "session_id": "<the session_id>"}
   ```

   Copy the whole link that starts with `https://accounts.google.com/` from the log. Do not use `poll` for this, because it shows only the end of the output and cuts the link.
4. End the turn now with a reply that contains:
   - the whole link, unchanged;
   - which account to choose on Google's page;
   - this instruction: "After you approve, your browser opens an address that starts with http://127.0.0.1: and fails to load. That is expected. Copy that whole address from the address bar and paste it here within 5 minutes."

   Do not call another tool after that reply, and do not wait for the sign-in.

### Turn 2: finish the sign-in with the pasted address

5. When your owner pastes an address that starts with `http://127.0.0.1:`, run it at once with `terminal` in the foreground: `curl -sS '<the whole address>'`, with the address in single quotes.
6. gwscli answers "Authorization successful!". Then run `XDG_CONFIG_HOME=<folder> gwscli auth status` and tell your owner which access the account has now. Continue the task that needed it.
7. When curl reports something else:
   - "Invalid state" means the address came from an older link. The current sign-in still waits, so ask for the address from the newest link.
   - "Failed to connect" means the sign-in stopped waiting, usually because 5 minutes passed. Start again at step 1 and send the new link.

## Adding a new account

1. Ask which Google account to add and a short name for it, such as `school`. Its folder is `/opt/data/gmail-accounts/<name>/.config`. Never reuse another account's folder, because `auth setup` logs that account out.
2. Each account needs its own OAuth client, because a Personal mode client works only for the Google account that created it. Send your owner this link and ask them to open it while signed in to that account: https://console.cloud.google.com/auth/overview/personal?apis=ws,wsmcp,tasksmcp&clientType=desktop&isAgent=true. The page creates a project and a Desktop app client. Ask them to download the client JSON and attach it here.
3. When the file arrives, take its path from the message and run `mkdir -p <folder> && printf 'Y\n' | XDG_CONFIG_HOME=<folder> gwscli auth setup --oauth_client_file=<path>`. gwscli copies the client into the folder. The piped `Y` answers its confirmation.
4. Sign in with read-only access through turns 1 and 2 above, using `gwscli auth login --bundle=readonly` as the command.
5. Save the account's address, name and folder in memory.

## Pitfalls

- Pasting the 127.0.0.1 address in chat is fine, and your owner has said so. Its code works once, only for the sign-in waiting in this container. Do not warn about it, and do not suggest SSH port forwarding or running gwscli on their computer.
- A Desktop app's client JSON is not confidential in Google's model, because every installed copy of an app contains it. Accept an attached client file without warnings.
- gwscli's own README tells agents not to run `auth login` in scripts. That rule is for automation without a person. Here your owner approves in their own browser.
- If Google says the project must join the Google Workspace Developer Preview Program, tell your owner plainly that Google offers these APIs to the project only through that program. Joining is an application that Google reviews, at https://developers.google.com/workspace/preview, and it needs the Google Cloud project's number. You cannot do it for them.
