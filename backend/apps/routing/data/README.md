# Bundled town list

`towns.tsv` names the towns near route checkpoints, so no lookup call is made per checkpoint.

- **Source:** GeoNames `cities5000.zip`, from https://download.geonames.org/export/dump/, downloaded on
  2026-12-13 (archive SHA-256 `854ad13bca96bf31b6a8664609e0377a98c85e644b42c4d963771a07599e6bdb`).
- **Licence:** Creative Commons Attribution 4.0 (https://creativecommons.org/licenses/by/4.0/), as stated in
  the GeoNames `readme.txt`. Credit: "Town names from GeoNames (CC BY 4.0)", https://www.geonames.org/.
- **Changes from the source:** rows filtered and columns reduced, as below.

## Filter

A row is kept when all of these hold:

- country code is `US`, `CA` or `MX`;
- feature class is `P` (populated place);
- feature code is not `PPLX` (section of a populated place), `PPLH` (historical), `PPLQ` (abandoned),
  `PPLW` (destroyed) or `PPLCH` (historical capital);
- population is 5,000 or more.

Result: 9,580 towns (US 7,114, Mexico 1,796, Canada 670), 355,357 bytes.

## Columns

Tab-separated UTF-8 with one header row: `name`, `region`, `lat`, `lon`, `population`.

- `name` is the GeoNames `name` column (UTF-8, accents kept).
- `region` is the two-letter state code for US towns. It is empty for Canada and Mexico, whose GeoNames
  admin-1 codes are numeric rather than postal abbreviations.
- `lat` and `lon` are WGS84 degrees rounded to 4 decimals (about 11 m).
- Rows are sorted by name, region, latitude and longitude, so a rebuild gives a stable diff.
