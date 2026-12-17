*[Documentation](README.md)*

# Discord announcements

Tell the players when the wiki grows: a new page, a changed page, a new session, posted in the
Discord channel of the table with a link back to the wiki.

It is a module, **off by default** because it sends text out of your site (`ENABLE_ANNOUNCEMENTS=true`,
or *Instance settings* > *Modules*). Turned off, nothing is sent and *Discord webhooks* leaves the
menu; the webhooks you made are kept.

## Create a webhook

1. In Discord, open the settings of the channel, *Integrations*, *Webhooks*, *New Webhook*, then
   *Copy Webhook URL*.
2. In the admin, *Discord webhooks* (under *Instance*), *Add*, paste the address.
3. Choose what this channel gets: *New pages*, *Changed pages*, *Sessions* (all three are ticked for a
   new webhook). A webhook made before *Changed pages* was ticked by default keeps its own choice.

The address is a secret: anyone who has it can post in your channel. The admin asks for it like a
password and never shows it again; leave the field empty to keep the stored one. Only
`https://discord.com/api/webhooks/…` addresses are accepted (and the `discordapp.com` ones). *Send a
test message* checks that the channel answers.

You can have several webhooks. One linked to a **campaign** is the channel of that table: it gets
the sessions of the campaign, whoever may read it. One without a campaign is a general channel.

## What is announced

A channel is read by people the wiki does not know, so a general channel only gets what every
visitor can read:

| | General channel | Channel of a campaign |
|---|---|---|
| A page | public, published, not under an unpublished page | the same |
| A session | its campaign is public | the sessions of its campaign |

- A **new page** is announced when it is created, or when it becomes readable by everyone.
- A **change** is announced only if what a visitor reads changed (the title or the text). Fixing a
  [GM note](writing-pages.md#gm-notes) or a hidden property tells nobody anything.
- A message holds the title, the first lines of the text, the type or the campaign, and a link. It
  never holds a GM note, and it never mentions anyone (`@everyone` in a title is plain text).
- Announcements are made when you save in the admin. Moving a page, restoring a version, bulk
  actions and the import announce nothing.

## Without announcing

When a webhook could receive what you are saving, the form has a *Discord* tab with the box
*Do not announce on Discord*, for a minor correction.

## When Discord does not answer

Saving never waits for Discord: the message is sent after the save, in the background, and a
failure only leaves a line in the server log (with the name of the webhook, not its address).
