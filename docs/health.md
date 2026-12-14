*[Documentation](README.md)*

# Wiki health

Reports on the state of the wiki, for those who write it.

## Wanted pages

A link to a page that does not exist is shown in red. *Wanted pages*, in the admin menu under
*Pages*, gathers them all: what has been named at the table and is still to be written.

![The wanted pages](images/wanted-pages.webp)

Each line is one missing page, however its links were written, with the texts that link to it: pages,
sessions and calendar entries. The most linked come first.

*Create this page* opens the form of a new page with its title and slug already filled in, and its
parent when the link named a folder (`[[Salt Hollow/The Old Pier]]`). Once saved, the links lead to
it.

Links written in a GM note, in code or only in a translation are not listed. The sessions and the
calendar are left out while their module is off.

The list is for staff accounts that may change pages.

## Orphan pages

A page that nothing refers to is only found by browsing the tree or searching. *Orphan pages*, in
the admin menu under *Pages*, lists them, in the order of the tree.

![The orphan pages](images/orphan-pages.webp)

A page leaves the list as soon as something refers to it:

- a link in the text of another page;
- a relation with another page, in either direction;
- a session that links to it or names it among its entities;
- a marker of a map;
- a calendar entry, by its page or by a link in its description.

The sessions, maps and calendar count while their module is on. Links written in a GM note, in code
or only in a translation do not count, nor those written in a draft.

The home page and the folders (pages without text) are not listed, nor are drafts and the pages
under them.

*Find where it is named* opens the page's editor and searches for the
[texts that already name it](#unlinked-mentions) without a link: the quickest way to attach it to
the rest.

The list is for staff accounts that may change pages.

## Unlinked mentions

A page title written as plain text, where a link could be: *Drakor* in a paragraph while the page
*Drakor* exists. Under the editor of a page or of a session, *Unlinked mentions* lists them by the
page they name, with the line and what surrounds each one.

![The unlinked mentions under the editor](images/unlinked-mentions.webp)

*Link* writes the `[[link]]` there, keeping the text as you wrote it. *Link all* links the first
mention of each page, and one undo takes it all back. Nothing is changed until you save.

On a page, those who may change it also see how many pages its text names without a link; the count
leads to the list. *Pages that name it without a link*, below, works the other way round: after
writing a page, it finds the pages and sessions where its name was already written, and opens their
editors.

What counts as a mention:

- the title of a page, or one of its former addresses, as whole words; case and accents are ignored;
- at least four letters or digits: shorter titles are too often words of the language;
- in the text a reader sees: not in a link, in code, in a heading or in a GM note;
- a page the text already links to is not listed again: one link is enough.

Translations are not searched, and a name cut over two lines is not found. A title that is also a
common word can be left out with *Ignore this title*, for the whole wiki; delete it under *Ignored
titles*, in the admin menu under *Pages*, to report it again.

The mentions are for staff accounts that may change pages (sessions: that may change sessions).

## Turn it off

`ENABLE_HEALTH=false`, or *Instance settings*. The lists leave the admin and their addresses answer
"not found"; missing links stay red in the texts, and the ignored titles are kept.
