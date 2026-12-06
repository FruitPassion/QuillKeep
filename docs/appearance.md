*[Documentation](README.md)*

# Look of the site

*Instance settings* > *Appearance*, in the admin. Environment variables win and lock their field
(see [Configuration](configuration.md#identity-and-look)).

![Instance settings with the live preview](images/appearance.webp)

- **Identity**: name, tagline, description, logo, favicon, footer text, default language.
- **Theme**: nine ambiances (classic, parchment, forest, arcane, neon for cyberpunk, chrome for
  science fiction, brass for steampunk, blood for horror, dust for western), each with a light and
  a dark mode. A theme tints the greys of the whole site and sets the bars, colours and fonts;
  every setting below can still be changed on top of it.
- **Colours**: accent, secondary, header and footer. Text colours are picked for contrast. Each
  type of page has its own colour, adjustable.
- **Fonts** for titles and text, served by your instance (nothing is requested from a font
  service). You can upload your own (woff2, woff, ttf, otf): check that its licence allows it.
- **Ambiance**: background texture or image (with a veil to keep the text readable), corners,
  cards, and a banner on the home page. Uploaded images are shrunk and stored as WebP.
- **Cover image**: per page, in the page itself.

The **live preview** shows a sample page, the home page or any page, and follows every change
before you save. It has dark and light buttons and warns about colours that are hard to read.

Visitors choose light or dark with the sun / moon button; until then, their system decides.

![Dark mode](images/dark.webp)
