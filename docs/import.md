*[Documentation](README.md)*

# Import

Bring in a world that is already written: an Obsidian vault, or any folder of Markdown files.

Import is a module, on by default (`ENABLE_EXCHANGE`, or *Instance settings*). Turn it off and the
screen and the command disappear; pages already imported stay.

## From the admin

*Import*, in the admin menu under *Pages*, for accounts that may add pages.

![The import form](images/import.webp)

1. Zip the folder of your notes and choose the archive. An archive of the folder itself (`Vault/…`)
   is read from inside it.
2. Choose where the pages go (*Import under*, the address of a page, such as `world/places`; empty
   is the top of the wiki), who can read them, and what to do when a page already has the address.
3. *Preview the import* says what would be created, which `[[links]]` lead nowhere and what could not
   be understood. Nothing is changed yet.
4. *Import* does it, all or nothing: if a page cannot be made, none is.

![The preview](images/import-preview.webp)

The archive is kept for an hour for the preview, then forgotten (an account keeps one at a time).
20 MB at most through the web server, with 1000 pages and 150 images at most: the gateway gives up
on a request after 30 seconds, and a larger import would go on without telling you how it ended. For
a larger vault use the command, which has no limit.

## From the command line

```sh
python manage.py import_markdown ~/notes/ashfall            # a folder
python manage.py import_markdown ashfall.zip --under world  # an archive, under a page
python manage.py import_markdown ~/notes/ashfall --dry-run  # only say what would happen
```

| Option | |
|---|---|
| `--under ADDRESS` | Address of the page to import under (default: the top of the wiki) |
| `--visibility private\|public` | Who can read the pages (default: `private`) |
| `--on-conflict skip\|rename` | See below (default: `skip`) |
| `--user NAME` | The account the first version of each page is credited to |
| `--dry-run` | Change nothing |

## What becomes what

- **Folders** become pages without a text of their own, and **files** (`.md`, `.markdown`) the pages
  inside them. A note called like its folder (`Cities/Cities.md`, or `Cities.md` next to `Cities/`)
  is the text of that folder.
- **The title** is the name of the file, as in Obsidian, or `title` in the properties.
- **`[[Links]]`** are the wiki's own syntax and stay as they are: `[[Title]]`, `[[Title|text]]`,
  `[[Title#Heading]]`. Links written `[text](other-note.md)` become `[[Title|text]]`. Links that
  lead nowhere are listed, and appear in *Wanted pages* once imported.
- **Properties** (the YAML block at the top): `tags` become tags, `type` the type of page
  (`character`, `place`, `item`… or the key of the type), `aliases` other names that links can use.
  The rest is left out.
- **Images** that notes show, `![[map.png]]`, `![[map.png|300]]` (a width) or `![](images/map.png)`,
  are stored like the images of the editor (PNG and JPEG become WebP) and the note points to them.
  Only the images that notes show are imported, each once.
- Code is left alone: nothing in a code span or a code block is changed.

Left out, and said in the preview: hidden folders (`.obsidian`, `.git`), files that are neither notes
nor images, notes over 2 MB, a note embedded in another (`![[Other note]]`: it stays as written),
properties that cannot be read.

## When a page already has the address

A folder that exists already receives the pages; its own text is not touched. For a note,
*Leave the page of the wiki* skips it and lists it, and *Import the note under another address* adds
`-2` to its address. Two notes of the same address in the vault are both imported, the second under
another address. A name the site uses itself (`admin`, `maps`, `graph`…) is changed the same way.

## Who reads what

Imported pages are **private** unless you say otherwise: a vault often holds what players must not
read. Open them once you have looked at them, or choose *Everyone who can read the wiki*.
The text of the notes is imported as written: Obsidian comments (`%% … %%`) are not removed, nor
are secrets written in a note. Wrap them in a [GM note](writing-pages.md) first.
