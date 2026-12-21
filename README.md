# ProPresenter Tools

A collection of small integration utilities that connect other systems to
[ProPresenter](https://renewedvision.com/propresenter/) for live church
production. ProPresenter has no plugin system, so each tool lives outside the
app and drives it through ProPresenter's official network API (7.9+).

The tools are built for a working production booth: small, single-purpose,
and conservative — they suggest or display, and a human operator stays in
control of what reaches the screen.

## In development

- **Now Playing Bridge** — watches the booth's Spotify account and keeps a
  ProPresenter message updated with the current song's title and artist, for
  pre- and post-service music.
- **Parent Call Bridge** — receives a child's pickup code by text message and
  displays it in a ProPresenter message for a set time, so parents can be
  paged from the main room without interrupting the service.
- **Slide Co-Pilot** — listens to what is actually being sung or said and
  matches it against the slide library, suggesting the next slide, catching
  unplanned jumps within a song, and recognizing a song the band starts that
  isn't in the playlist. Assist mode first: the co-pilot suggests, the
  operator confirms.

## Status

Early development. Each integration is developed on its own branch and merged
to `main` when it is ready to use.
