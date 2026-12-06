# Security policy

## Reporting a vulnerability

Please **do not open a public issue** for a security problem.

Use **Report a vulnerability** in the *Security* tab of the repository (GitHub's private
vulnerability reporting): only the maintainers see the report.

Include what you found, how to reproduce it, and the version (or commit). You will get an answer
as soon as possible, and credit in the changelog if you wish.

## Supported versions

Only the latest release receives security fixes.

## Running an instance safely

- Serve it over HTTPS (set `SITE_URL=https://…` behind a TLS-terminating proxy): this turns on HSTS and
  secure cookies.
- The first-start setup screen is protected by a token; do not expose a fresh instance and leave it
  unconfigured. Create the administrator from `ADMIN_*` to skip the screen.
- Use strong passwords: local sign-in is enabled. With registration closed, only an administrator
  can create accounts.
- Uploaded images under `/media/` are public to anyone who knows the address, even when the wiki is
  private.
- Back up the `data` volume (database, uploads, `secret_key`) and keep the backups private.
