# Attribution: library.json

`library.json` is derived from the **Trilogy** dataset by Joshua Hagedorn,
https://github.com/j-hagedorn/trilogy (DOI 10.5281/zenodo.6575263), licensed under
[CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/).

Trilogy draws on these works (its README asks users to cite the first two as well):

- D. L. Ashliman, *Folktexts: A library of folktales, folklore, fairy tales, and mythology*,
  http://www.pitt.edu/~dash/folktexts.html (the `aft` annotated tales; every `data_source` here is "Ashliman's Folktexts").
- Stith Thompson, *Motif-Index of Folk-Literature* (Bloomington: Indiana University Press, 1955) (the `tmi` motifs).
- The Aarne-Thompson-Uther (ATU) tale type index (the `atu_df` and `atu_seq` tale types and their motif sequences).

## Derived data and share-alike

`library.json` is an adaptation of Trilogy (selected fields, filtered, encoding fixed, names trimmed),
so it is also released under **CC BY-SA 4.0**. If you redistribute it or a further adaptation,
keep this attribution, link the license, say that changes were made, and use the same license.
This applies to the data file, not to the Archetype Forge code or to stories a writer makes with it.

What was kept: ATU tale-type ids and names, the motif ids in each type, TMI motif ids, names and
chapters, and for each tale type up to 10 example tales (title, culture/provenance, collector/source
citation, data source). **No tale texts are stored**: the Forge offers a motif or tale type as
inspiration with attribution and never copies a plot.

## Exclusions (sacred narratives are never offered as material to borrow)

Rebuild with `uv run python scripts/build_library.py`; the same rules are in its header and in `meta.exclusions`.

1. **TMI chapters A (Myths) and V (Religion)** are dropped: creation, gods, cosmology, religious services.
2. **ATU 750-849** (ATU's "Religious Tales" chapter) is dropped by tale-type number. `atu_df.csv`
   labels everything from 750 to 1199 "Religious Tales", but in ATU 850-999 are Realistic Tales and
   1000-1199 Tales of the Stupid Ogre, so those are kept, and every type's `chapter` comes from its ATU number.
3. **Religious words**: a tale type, motif or example-tale title whose name contains one of
   God, Gods, Goddess(es), deity/deities, divine, Christ, Jesus, Saint(s), St., Virgin Mary, Madonna,
   Our Lady, apostle(s), Allah, prophet(s), Muhammad, Mohammed, Buddha, Bodhisattva, Moses, Solomon,
   Noah, Adam, Abraham, Sabbath, Heaven, Hell, angel(s), Bible, Biblical, holy, Christianity, Judaism,
   Islam, Mohammedanism, Hinduism, Buddhism (whole words,
   case-insensitive) is dropped. For an example tale only that tale is dropped from the sources.
4. **Kept on purpose**: the Devil, Satan, priests, churches, clergy and Death. In folktales the Devil
   is mostly a dupe or ogre (ATU 1000-1199, TMI G303) and clergy jokes (ATU 1725-1849) are secular
   anecdotes; the Devil's religious legends (ATU 810-826) are already dropped by rule 2.
