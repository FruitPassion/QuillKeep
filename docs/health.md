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

## Turn it off

`ENABLE_HEALTH=false`, or *Instance settings*. The list leaves the admin and its address answers
"not found"; missing links stay red in the texts.
