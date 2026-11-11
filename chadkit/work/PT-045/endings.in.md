# More endings, and what else may read as a mark

A file that ends with a fenced block:

```python
print("last line of the file")
```

md2gdoc file: `after_fence.md`

1. A file that ends
2. with an ordered list

md2gdoc file: `after_ordered.md`

A file that ends with a rule.

---

md2gdoc file: `after_rule.md`

A file that ends with an HTML comment.

<!-- a whole-line comment, the last line of the file -->

md2gdoc file: `after_comment.md`

Marks written with an entity, which the join check does not read as marks:

md2gdoc file&#58; entity_colon.md

&nbsp;md2gdoc file: entity_nbsp.md

md2gdoc&#32;file: entity_space.md

A fence opened three spaces in and never closed:

   ```
   three spaces in

md2gdoc file: `after_indented_fence.md`

The end.
