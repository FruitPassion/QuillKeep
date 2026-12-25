*[Documentation](README.md)*

# Operations

## Several wikis

One instance is one Compose project with its own volumes. Give each its own project name, port and
env file:

```sh
ENV_FILE=world-a.env docker compose -p world-a --env-file world-a.env up -d
ENV_FILE=world-b.env docker compose -p world-b --env-file world-b.env up -d
```

with, for instance, `HTTP_PORT=8081` and `SITE_URL=http://localhost:8081` in `world-b.env`.

## Behind a reverse proxy

Set `SITE_URL` to the public `https://` address and let your proxy terminate TLS and send
`X-Forwarded-Proto`.
[`docker-compose.override.example.yml`](../docker-compose.override.example.yml) is a Traefik
example: copy it to `docker-compose.override.yml`.

The bundled nginx looks the application up through the DNS server of the container network
(`127.0.0.11`, Docker's own, by default). On another runtime, set `NGINX_RESOLVER`: the network
gateway address with Podman, the cluster DNS (`kube-dns`) on Kubernetes. `NGINX_UPSTREAM`
(default `web:8000`) is the address of the application.

## Backup

Everything an instance owns is in its `data` volume: the SQLite database, the uploaded files
(`media/`) and the secret key. The site is **not stopped** to back it up: the database is copied
with SQLite's own `VACUUM INTO`, which reads one consistent snapshot while the site keeps writing.

- **Download**: *Instance status* > *Download a backup*. A `.tar.gz` of the database and the
  uploads is made while it is sent to your browser: nothing is kept on the server. It needs the
  *Can download a backup* permission (superusers have it), which you can give to a group.
- **Automatic copies**: tick *Automatic backup* in *Instance settings* (or `AUTO_BACKUP=true`). Once a
  day the application writes a copy into `data/backups/` and keeps the latest seven
  (`BACKUP_KEEP`). *Instance status* shows the date of the last backup and warns when it is old or
  when the automatic copy has stopped.
- **By hand, or from a cron job on the host**:

  ```sh
  docker compose exec web python manage.py backup [--keep 14]
  docker compose cp web:/data/backups/. ./backups      # then copy them off the server
  ```

The copies in `data/backups/` are on the **same disk** as the site: they protect against a mistake,
not against losing the disk. Download one from time to time, or copy the folder elsewhere.

A backup holds the accounts, the GM notes and the secret key: keep it private. The copies on the
server are readable by the application's user only and are never served by the gateway.

## Restore

Restoring replaces the database and the uploads with those of the backup, so the site must be
stopped. From the directory of the instance:

```sh
docker compose stop web gateway
docker compose run --rm --no-deps -v "$PWD":/backup --entrypoint python web \
  manage.py restore /backup/quillkeep-20261206-031500.tar.gz --yes
docker compose up -d
```

The archive is read and its database checked before anything is replaced, and the data it replaces
is first kept in `data/backups/before-restore-*.tar.gz` (those are never removed automatically). The
copies in `data/backups/` stay as they are. On a new server, create the stack, restore as above,
then start it.

## Update

Back up first (*Download a backup*), then `git pull && docker compose up -d --build` (or `docker compose pull` with
`WIKI_IMAGE` set). Database migrations run at start. Read the
[changelog](../CHANGELOG.md) before.

When updating from 0.1, run `rebuild_page_links` once (see below), so that the `[[links]]` already
written in your pages and sessions are recorded.

The update also dates the existing pages for the
[recent pages](organising.md#recent-pages-on-the-home-page) of the home page: their creation stands
for their publication, and their history gives when their text last changed. Nothing to run.

It also makes the thumbnails of the existing maps, shown in the list of the [maps](maps.md). Nothing
to run.

When updating to the version that brings [page templates](writing-pages.md#templates), give the
*Page template* permissions to the groups that write them (*Groups* in the admin): the update does
not add them to any group, and only superusers have them until then.

When updating from 0.3 or older, run `rebuild_index` and `rebuild_page_links` once (see below) if a
[GM note](writing-pages.md#gm-notes) has another block inside or is written in a quote: the search
index and the recorded links may still hold a part of it, read by the former version.

## Instance status

*Instance status* in the admin (same permission as *Instance settings*) shows the version, database
and uploads size, free disk space, the last backup, search index, performance, e-mail and Discord setup, the
settings the environment forces, and warnings (debug mode, plain HTTP on a public wiki, outdated
search index). No secret value is displayed.

The container answers `/healthz` for health checks.

## Useful commands

```sh
docker compose logs web
docker compose exec web python manage.py changepassword <user>
docker compose exec web python manage.py rebuild_index          # search (also after changing the language)
docker compose exec web python manage.py rebuild_page_links     # links of the pages and sessions
```
