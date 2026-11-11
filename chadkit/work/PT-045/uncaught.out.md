# **What the join check does not catch**

A mark-like line indented by one space:

md2gdoc file: one\_space.md

And by three:

md2gdoc file: three\_spaces.md

A list item that opens a fence and never closes it:

- item

```
code in the item

```

md2gdoc file: `after_open_fence.md`

Text after that mark.

A paragraph with a comment opened mid-line \<\!-- open

md2gdoc file: `after_open_comment.md`

Text after that mark, and the close \--\> here.

The end.