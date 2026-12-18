# Notes for agents

A Jekyll 3.9 blog, built by GitHub Pages without custom plugins. Liquid
includes and `_data` files work; Ruby plugins don't.

- `make serve` shows the site as readers see it.
- `make serve-drafts` adds every draft in `_drafts/`. Drafts then count as
  published: every link and every series box shows.

## Table of contents

A post with three or more `##`/`###` headings has a table of contents just
before its first heading: a Markdown list of `[Heading](#anchor)` links, with
`###` entries indented two spaces. Take each anchor from the built page's
heading `id`, not by hand, and update the list when headings change.

## Files for one post

Files that only one post uses go in a folder named after the post's slug, the
filename without its date:

- `assets/<slug>/` for images and scripts.
- `_includes/<slug>/` for widgets.
- `_data/<slug>/` for the data a widget draws. Read it with brackets, since
  slugs have hyphens: `site.data["<slug>"].matrix`.

Some older folders predate this rule and use other names. Don't rename an
asset folder once its post is published: the rename changes the files' public
URLs.

## Links between posts

In drafts, link to another post with the xref include, never a plain Markdown link:

```liquid
{% include xref.html url="/programming/what-survives-a-crash.html#steal-and-force" text="What survives a crash" %}
```

It renders a link once the target is in `_posts/`, and "*text* (coming soon)"
before that. A post can then ship while it still cites drafts, and its links
turn on by themselves as the targets ship.

The include can't reach links built in JavaScript or HTML. An include that
hard-codes a post URL must look the post up in `site.posts` itself. See
`var READS` in `_includes/carving-a-database-at-its-joints/tracer.html`.

## Series

Each series has a data file, `_data/series/<key>.yml`. Each of its posts names
it in front matter with `series: <key>`. In a numbered series, the data file
is the only place that lists the parts. Posts don't carry a part number, a
series URL, or a hand-written list of parts.

```yaml
title: "Databases"               # label in post lists: "[Databases] 1."
name: "series on databases"      # phrase in the box: "This is Part 1 of a seven-part series on databases."
show_series: false               # whether readers see it as a series yet
intro: /programming/db-series-intro.html   # optional
parts:                           # optional; order sets the part numbers
  - title: "Carving a database at its joints"
    url: /programming/carving-a-database-at-its-joints.html   # omit for a part not yet drafted
    summary: "*where the copies go*: ..."
```

- **The box.** The post layout renders the "This is Part N of..." box atop
  each part, from `parts`. Posts never include it themselves. Parts not
  published yet are listed without a link and marked "(coming soon)".
- **The post-list prefix.** On the home page, "[title] N." comes before each
  part's title. A series without `parts` (Keys, names and
  authority) gets the label but no number and no box.
- **`show_series`** turns both on for readers. Leave it off until enough parts
  are out for the list to help. `make serve-drafts` shows both regardless.
- **Intro link.** The series label links to `intro` only once the intro is
  published.
- **`standalone: true`** marks a collection of posts with no reading order,
  such as Design Tradeoffs. It has no `parts`: the collection grows without
  bound, so its intro lists the posts by hand. The box is one line that
  links to the intro, and the post-list prefix has no number. To add a post,
  give it the `series` key and add it to the intro's list.
- **`hidden: true`** in a post's front matter keeps it off the home page.
  Design Tradeoffs uses it for its intro, which readers reach only through
  the series label and the box.

## Publishing a post

1. `git mv` it from `_drafts/<series>/` to `_posts/`, with today's date in
   the filename and in `date:`. Permalinks carry no date, so the URL stays
   the same. Most posts go in `_posts/` flat. Design Tradeoffs posts go in
   `_posts/design-tradeoffs/`, from `_drafts/design-tradeoffs/`. Folders
   inside `_posts/` don't become categories, so they don't change URLs.
2. Set `description:` in front matter. Without it, link previews use the
   post's first block, which is often a quote or a table of contents.
3. Build with `make serve` and check the post as a reader sees it.

Hold a series intro back until it says something Part 1 doesn't, usually
when Part 2 ships. Turn on `show_series` when the list of parts starts to
help readers.
