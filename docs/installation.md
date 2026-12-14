*[Documentation](README.md)*

# Installation

You need Docker with the Compose plugin.

```sh
cp .env.example .env        # optional: every setting has a default
docker compose up -d --build
docker compose logs web     # shows the setup token
```

Open <http://localhost:8080/setup/> and enter the token. The language is preselected from your
browser, then from the server's settings, then English. Then:

1. Create the administrator account.
2. Name your wiki and choose its modules (campaigns, calendar, several languages).
3. Optionally, set up Discord sign-in.

The setup screens disappear once done (they answer 404 afterwards).

## Without the setup screen

For automation or tests, create the administrator from the environment:

```sh
ADMIN_USERNAME=admin ADMIN_PASSWORD='a long passphrase' docker compose up -d
```

## A demo world

To look around before writing anything, fill an empty wiki with a made-up world: about a hundred
linked pages, game master notes, relations, a map with its markers, a calendar with two eras and a
history, and a campaign of five sessions:

```sh
docker compose exec web python manage.py seed_demo
```

## Development

```sh
docker compose -f docker-compose.dev.yml up --build      # https://localhost, hot reload
```

Without Docker, and everything a contribution needs: see [CONTRIBUTING](../CONTRIBUTING.md).

## Next

- Put it online: [Operations](operations.md#behind-a-reverse-proxy)
- Choose who can read and sign in: [Accounts and access](accounts.md)
