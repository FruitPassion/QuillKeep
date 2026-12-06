*[Documentation](README.md)*

# Accounts and access

## Registration

Set with `REGISTRATION_MODE` or *Instance settings*.

- **Closed** (default): an administrator creates the accounts.
- **By invitation**: *Invitations* > *Add* gives a link, valid 7 days and usable once, to send to
  the person. They choose their username and password, or sign up with Discord.
- **Open**: anyone can sign up.

Players do not need access to the admin: only **staff** accounts do.

## Roles

Every account is a **player** or a **game master** (*Users* > the account > *Profile* > *Role*).
Superusers count as game masters. Only game masters see [GM notes](writing-pages.md#gm-notes): a
staff account that is not a game master can edit pages but does not see them.

## A private wiki

`PUBLIC_READ=false` sends visitors to the sign-in page.

Uploaded images are served directly by the web server (`/media/`) and stay reachable to anyone who
knows their address: do not rely on a private wiki for secrets in pictures.

## Discord sign-in

Create an application in the [Discord developer portal](https://discord.com/developers/applications)
and register `<SITE_URL>/accounts/discord/login/callback/` as its redirect URL (the admin shows
it). Set `DISCORD_CLIENT_ID` and `DISCORD_SECRET`, or fill them in *Instance settings*.

With registration **closed**, only the Discord IDs listed under *Allowed Discord users* can sign
in; with registration **open**, any Discord account can.

## E-mail

With `EMAIL_URL` set to an SMTP server, the sign-in page offers "Forgot your password?", and
`EMAIL_VERIFICATION` can ask people to confirm their address.

Without it, reset a password from a terminal:

```sh
docker compose exec web python manage.py changepassword <user>
```
