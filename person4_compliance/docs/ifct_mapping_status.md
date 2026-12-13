# IFCT 2017 nutrition data: status

**The IFCT 2017 values are not included in the current version.**

- The copyright page of ICMR-NIN's *Indian Food Composition Tables 2017* encourages use of the data, but requires prior written permission to store or reproduce it electronically for creating a product. We have no written permission on record.
- `data/ifct_subset.csv` and `data/ifct_mapping_register.csv` therefore hold column headings only.
- The calculation code in `label/builder.py` is unchanged. It is tested with made-up numbers in `tests/sample_nutrition.csv`.
- Labels show nutrition as incomplete. Missing values are never guessed or shown as zero.

**Before adding the values back:** get written permission from ICMR-NIN covering electronic storage, redistribution and use in the app, then check each value against the official tables.

Source: https://www.nin.res.in/ebooks/IFCT2017_16122024.pdf
