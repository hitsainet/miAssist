---
title: Connect a client to an app
---

# Connect a client to an app

This page is about connecting an MCP client (Claude Code, Codex, claude.ai) **directly to an app's
own MCP server**: miWorkbench, miDataworks or miForge. To connect a client to miAssist itself, see
[Connect](./connect.md): miAssist needs no approval and nothing on this page applies to it.

Each app's MCP server lets a client connect with **one Approve click in that app**. There is no
account, no password and no secret to copy. The client registers itself, opens a page in your
browser, and waits. You click **Approve** in the app's **Approvals** page, and the client gets its
own credentials, which it keeps and renews by itself.

miServer has no MCP server of its own: its tools are served by miWorkbench's. A client connected to
miWorkbench reaches them.

## Before you start

You need the app's **https** MCP address: `https://<the app's MCP host>/mcp`. The examples below
use `https://mcp-forge.example.com/mcp`. Use the address your installation gives each app, and do
the steps once per app.

The approval works only over https. Every client refuses to send its credentials to a plain
`http://` address on your local network, and an app does not offer the approval there. So connect
every client, on your local network too, through the app's https address. A plain http local
address keeps accepting only the old shared token, and only until that token is retired (see
[The old shared token](#the-old-shared-token)).

## What happens when you connect

1. You add the address to your client. The client calls it, is told it needs approval, and
   registers itself with the app.
2. Your browser opens the app's **authorize page**. It shows the client's name and says
   that it is waiting for approval in the app's **Approvals** page, with a link to that page.
3. In the app, open **Approvals**. The request says which client wants to use the app's tools, from
   which address and browser, and where the app will send the client back to. When that address is
   not on the requesting machine, the request carries a warning: check that you expected it.
4. Click **Approve**. The authorize page continues by itself, and the client is connected.

The request waits 10 minutes. If nobody answers, or you click **Deny**, the client is refused, and
a denied client can ask again only after 10 minutes.

Agents cannot approve or deny a connection, and no MCP tool can list or change connected clients.
Only you, in the app's own pages, can.

## Claude Code

Add the server with its address only, then sign in:

```bash
claude mcp add --transport http miforge https://mcp-forge.example.com/mcp
claude mcp login miforge
```

You can also sign in from inside Claude Code: run `/mcp`, choose `miforge`, and choose
**Authenticate**. Your browser opens the authorize page. Click **Approve** in miForge →
**Approvals**. Claude Code stores the credentials itself and renews them. Over SSH, add
`--no-browser` to `claude mcp login` and open the link it prints.

**Remove the old token first.** If the server's entry in `~/.claude.json` has a
`headers.Authorization` value (from an earlier `--header "Authorization: Bearer …"`), delete it.
While it is there, Claude Code keeps sending the old token and never switches to the approval.
`claude mcp logout miforge` signs the client out and revokes its credentials at the app.

## Codex on Windows

Add the server to Codex's configuration (`%USERPROFILE%\.codex\config.toml`) with its address only:

```toml
[mcp_servers.miforge]
url = "https://mcp-forge.example.com/mcp"
```

Then sign in from a terminal:

```powershell
codex mcp login miforge
```

Your browser opens the authorize page. Click **Approve** in miForge → **Approvals**. Codex keeps the
credentials in Windows Credential Manager and renews them by itself.

No environment variable, no Administrator shell and no restart are needed. **Remove the old token
first:** delete any `bearer_token_env_var` line from the server's section, and delete the Windows
environment variable it named. While that line is there, Codex keeps sending the old token.

`codex mcp login` for these servers needs Codex 0.77.0 or later, with no feature flag. If yours is
older, update Codex.

## claude.ai

1. In claude.ai, open **Settings → Connectors** and choose **Add custom connector**.
2. Give it a name and paste the app's https address, exactly as above, ending in `/mcp`. Leave the
   OAuth client ID and secret empty: claude.ai registers itself.
3. Choose **Connect**. A browser tab opens the authorize page. Click **Approve** in the app →
   **Approvals**.

claude.ai connects from Anthropic's cloud, not from your machine. The app's https address must be
reachable from there: if your installation admits only some source addresses, it must also admit
Anthropic's published outbound addresses for both the MCP address and its approval paths, which
share the host.

Its request always carries the non-local-address warning, because claude.ai brings you back to
`https://claude.ai/api/mcp/auth_callback`: that is expected for claude.ai. claude.ai registers a new
client each time you connect afresh, so each fresh connection asks for a new Approve.

## A client that cannot connect itself

For a client that cannot do the approval flow, the app can issue a key for that one client:

1. In the app, open **Connected clients** and choose **Add a client that cannot connect itself**.
2. Name the client. The app shows its key **once**: copy it into the client's configuration now.
   The app keeps only a fingerprint of it and cannot show it again.
3. Configure the client to send the key as a bearer token, in the header
   `Authorization: Bearer <the key>`.

The key is listed with the other clients and can be revoked like any of them. Use it only when the
approval flow is not possible: it is a secret that you carry by hand.

## See and revoke connected clients

Each app's **Connected clients** page, next to **Approvals**, lists every client you approved: its
name, the address it returns to, when it was approved, and when and from where it was last used.
**Revoke** ends that client's access at once; its next call is refused. Other clients keep working.

A revoke is final for that client: the app refuses it from then on, even at the authorize page. To
connect it again, the client must register afresh. Remove the server from the client and add it
again (Claude Code: `claude mcp remove miforge`; Codex: delete its `[mcp_servers.miforge]` section;
claude.ai: remove the connector), then repeat the steps above.

## The old shared token

Clients that use the app's old shared token keep working for a set window while every client moves
to the approval. Each app's health answer reports how often the old token is still used
(`legacy_mcp_token`), and the token is retired only when it is no longer in use. Move each client
to the approval before then.

## Troubleshooting

- **The browser page keeps waiting.** Open the app's **Approvals** page: the request is there. It
  expires after 10 minutes; start the connection again from the client.
- **The client says access was denied.** The request was denied or expired. A denied client can ask
  again after 10 minutes.
- **The client worked and now is refused.** Its access was revoked on the **Connected clients**
  page, it was unused for 90 days, or the same renewal was used twice (the app then ends that
  client's access as a precaution). Remove the server from the client, add it again, and approve
  it again: the old client is refused for good (see
  [See and revoke connected clients](#see-and-revoke-connected-clients)).
- **The client never asks for approval.** It is still sending the old token. Remove the static
  `Authorization` header (Claude Code) or the `bearer_token_env_var` line (Codex).
- **A client says sign-in failed on a local address.** The address is plain http. Use the app's
  https address.
- **claude.ai cannot reach the app.** Use the app's https address, and check that it admits
  Anthropic's outbound addresses.
