*[Documentation](README.md)*

# Several languages

By default a wiki has **one language**: the one chosen during the setup (*Site language* in
*Instance settings*). It is used everywhere, in the administration too, and addresses have no
language in them (`/kingdom/`).

The **Multilingual** module lets you write the content in several languages as well. It is off by
default.

## Turn it on

During the setup (step 2), in *Instance settings* > *Modules*, or with `ENABLE_MULTILINGUAL=true`.

Then:

- addresses start with a language: `/en/kingdom/`, `/fr/kingdom/`. A visitor without one is sent to
  the language of their browser (or the site language) and a menu in the header lets them switch;
- every text of the wiki gets a *Translation* section for each language other than the site language,
  in the administration (a tab on pages, campaigns and sessions);
- the first language you wrote in stays in the usual fields. It is the **site language**.

Turned off again, the wiki goes back to the site language only. Old addresses such as `/fr/kingdom/`
are redirected to `/kingdom/`. Translations are kept, and shown again if you turn the module back on.

## What can be translated

Pages (title and text), tags, navigation groups, relations, campaigns and sessions, maps, markers and
marker icons, the calendar (names of the calendar, months, eras and seasons, entries) and the identity
of the site (name, tagline, description, footer). A text that an environment variable fixes
(`SITE_NAME`...) is the same in every language.

Not translated: the weekdays of the calendar, and anything an environment variable fixes.

Addresses (slugs) are the same in every language. For that reason a page at the top of the tree
cannot be given the address of a language (`en`, `fr`...), nor one used by the site itself (`admin`,
`maps`...).

## What visitors see

When a text is not translated yet, the site language is shown, with a notice on pages, campaigns and
sessions: *Not available in Français yet: shown in English.* Titles fall back silently.

Search looks in the language of the visitor (translated text if there is one, otherwise the text of
the site language).

## Changing the site language

Texts already written are not converted: the fields keep what they hold, and what was a translation
stays a translation. Check them afterwards. The administration warns you when you change it while
translations exist.

## Operations

- `LANGUAGE_CODE` (`en` or `fr`) sets the site language and locks the field. It is also what the setup
  proposes, together with the browser's language and the server's (`LANGUAGE`, `LC_ALL`, `LANG`).
  Docker images usually have `LANG=C.UTF-8`, which names no language: English is proposed then.
- After changing the language or the module with an environment variable (not in the administration),
  rebuild the search index: `manage.py rebuild_index`. The instance status page shows when the number
  of search rows is not the expected one.
- Behind nginx, the pages the browser fetches in the background (link previews, map data) carry the
  language in the address (`?lang=fr`), because the gateway's cache ignores cookies and headers.
