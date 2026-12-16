# Favourites

A signed-in account can keep two personal marks on a page:

- **Favourite** (star): a page to come back to.
- **Read later** (bookmark): a page to read when there is time. Take the mark off once it is read.

The buttons are under the title of each page. A click puts the mark on, a second click takes it off.

![The Favourites page](images/favourites.webp)

## Your list

The star in the header (and at the top of the menu on a narrow screen) opens the *Favourites* page,
at `/favourites/`. It lists your favourites and your pages to read later, the most recent mark
first, with a button to take a mark off.

## Who sees what

- Marks are private: nobody else sees them, not even administrators, and no page tells that it was
  marked.
- A mark can only be put on a page you may read. If a page later becomes private to you or is
  unpublished, it leaves your list; the mark is kept and comes back with the page.
- Deleting a page or an account deletes its marks.
- Visitors who are not signed in have no buttons and no list. Their pages are the same for everybody
  and are still kept by the gateway.
