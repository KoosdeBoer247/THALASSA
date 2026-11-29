# Copy of the Thermopoulos correction module

THALASSA needs exactly two files from the Thermopoulos suite. They are included
here unchanged, so THALASSA runs on its own:

| File | SHA-256 |
|---|---|
| `era5_kustcorrectie.py` | `bb62c1352436b6e8024a6e434878a06c191669e3d667a984be70180028f242dc` |
| `era5_kustcorrectie_params.json` | `d1db5f07598dc1cab9599b7a03b81bacbb8ffa7f692b311ead365636b223987a` |

Source: github.com/KoosdeBoer247/thermopoulos, commit `4c03733`
(27 November 2026, "ERA5 land-sea correction: gradual transition 20-24 C
instead of a hard switch at 24 C"). MIT licence, © 2026 Koos de Boer.

Do not edit these files. THALASSA tests the suite's correction as it is; a
changed copy would no longer be the suite's own numbers. When the suite's
correction changes, replace both files with the new version and update the
commit and checksums above.

To use another copy of the suite instead (for example a newer one), give
`--suite <folder>` or set the environment variable `THERMOPOULOS_SUITE`.
