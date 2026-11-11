# **More endings, and what else may read as a mark**

A file that ends with a fenced block:

`print("last line of the file")`  
 

md2gdoc file: `after_fence.md`

1. A file that ends  
2. with an ordered list

md2gdoc file: `after_ordered.md`

A file that ends with a rule.

---

md2gdoc file: `after_rule.md`

A file that ends with an HTML comment.

md2gdoc file: `after_comment.md`

Marks written with an entity, which the join check does not read as marks:

md2gdoc file: entity\_colon.md

 md2gdoc file: entity\_nbsp.md

md2gdoc file: entity\_space.md

A fence opened three spaces in and never closed:

```
three spaces in

md2gdoc file: `after_indented_fence.md`

The end.
```

