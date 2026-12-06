# Copy of the Thermopoulos correction module

THALASSA needs exactly three files from the Thermopoulos suite. They are included
here unchanged, so THALASSA runs on its own:

| File | SHA-256 |
|---|---|
| `era5_kustcorrectie.py` | `f136a1f501818c4da3d030495c824ae1b1acf87bb6b1ca11a4a13a00daa1d1ec` |
| `era5_kustcorrectie_params.json` | `d1db5f07598dc1cab9599b7a03b81bacbb8ffa7f692b311ead365636b223987a` |
| `thermal_env.py` | `6bb9343bcc7d866ee9156ebd5182ed039354bf2000d7b7be8590c2d14c084596` |

Source: github.com/KoosdeBoer247/thermopoulos. `era5_kustcorrectie.py` from commit `e9bcdf2`
(6 December 2026, "ERA5 land-sea correction: f_land at local hour instead of UTC hour outside the
Netherlands"; THALASSA 1.10). The parameter file and `thermal_env.py` are unchanged since commit
`4c03733` (27 November 2026, "gradual transition 20-24 C instead of a hard switch at 24 C").
Until THALASSA 1.9.2 `era5_kustcorrectie.py` came from `4c03733`
(sha256 `bb62c1352436b6e8024a6e434878a06c191669e3d667a984be70180028f242dc`). MIT licence, © 2026 Koos de Boer.
`thermal_env.py` (globe temperature after Liljegren et al. 2008 and mean radiant
temperature after ISO 7726, as the Data Engine computes them) is taken from the
same commit and is used only by `11_indices.py` (added in THALASSA 1.7).

Do not edit these files. THALASSA tests the suite's correction as it is; a
changed copy would no longer be the suite's own numbers. When the suite's
correction or thermal module changes, replace the files with the new version and update the
commit and checksums above.

To use another copy of the suite instead (for example a newer one), give
`--suite <folder>` or set the environment variable `THERMOPOULOS_SUITE`.
