# GIPScycle WAXS dataset audit

**Audit date:** 2026-12-13  
**Status:** Archive verified and inspected; sample-to-metadata mapping complete.

## Repository and code review

The supplied `ash2material_starter.zip` contained the FastAPI starter, WAXS loader, download and inspection scripts, and three tests. These were extracted into the workspace without replacing existing files. The original loader expected `WAXS/Sample_N.dat` and a workbook containing `Sample_ID`; those assumptions match this archive. The loader previously reported matches only in the file-to-metadata direction and did not expose duplicate keys, blank keys, or metadata rows with no file. The inspector now reports both join directions and those quality checks. The downloader now verifies the published archive checksum before accepting the file, and the inspector verifies it before extracting.

## Source and archive

- Dataset: *Wide Angle X-Ray Scattering Data Set of Gypsum Compounds*, GIPScycle, version 1.0.1.
- Record: [Zenodo 10.5281/zenodo.21849209](https://zenodo.org/records/21849209)
- License: Creative Commons Attribution 4.0 International (CC BY 4.0), as displayed in the Zenodo Rights section.
- Download: `Data_v1_0_1.zip`, 10,492,543 bytes.
- Published MD5: `b2d69b838c3cc728648193c99419432b`.
- Local MD5: `b2d69b838c3cc728648193c99419432b` (match).

The archive contains `WAXS/`, `Data_supplement_file.xlsx`, `data_extraction.ipynb`, and `README.md`. It contains 1,920 files matching `WAXS/Sample_N.dat`.

## Sample and metadata audit

| Check | Result |
|---|---:|
| WAXS profiles | 1,920 |
| Metadata rows | 1,920 |
| Nonblank `Sample_ID` values | 1,920 |
| Unique `Sample_ID` values | 1,920 |
| Profile IDs matched | 1,920 |
| Profile files without metadata | 0 |
| Metadata IDs without a profile | 0 |
| Duplicate metadata IDs | 0 |
| Blank metadata IDs | 0 |
| `Number` values | Unique sequence 1–1,920; no nulls |
| Workbook columns | `Number`, `Sample_ID`, `Base Material`, `Contaminants`, `wt_contaminants_[%]` |

The contaminant field has 324 nulls; the README defines a dash as a pure reference material with no added contaminant, so these are consistent with the dataset's representation of controls, not missing sample identifiers. Sample IDs are filenames such as `Sample_1.dat`, so the loader's exact filename join is appropriate.

## Profile format and source discrepancy

Each `.dat` file is whitespace-delimited and begins with two numeric columns (2θ, intensity), consistent with the loader's first-two-columns parsing. All 1,920 profiles load successfully; each has exactly 750 rows. The measured axis in the checked profiles spans 0.052204° to 64.281° 2θ and increases monotonically.

The [published data descriptor](https://www.nature.com/articles/s41597-026-08677-z) describes 692 points per measurement, but this downloaded version 1.0.1 archive contains 750 rows in every profile. The archive itself, README, notebook, and workbook all identify the same 1,920-sample dataset. This point-count discrepancy should be resolved with the dataset authors before reproducing analyses that rely on the paper's 692-point grid; the application should use the observed archive data and avoid hardcoding 692.

The workbook uses `FDG_gypsum` for the FGD gypsum base-material category (48 rows); this appears to be a transposition in the category spelling. The dataset README describes those samples as FGD gypsum. Normalize this label only in a documented derived field if needed; preserve the source workbook unchanged.

## Scope and limitations

This is a recycled-gypsum WAXS contaminant dataset, including reference materials, prepared mixtures, and real-world recycling batches. It includes some FGD-gypsum base-material records but is not a paired conversion-experiment dataset. It does not support α-HH yield or product-quality prediction by itself. Contaminant concentrations are nominal preparation targets, not independently verified assay results, per the dataset README. No model training was performed.

## Reproducibility

Run `python scripts/download_datasets.py --dataset waxs` to fetch or checksum-verify the archive, then `python scripts/inspect_waxs.py` to produce `data/reports/waxs_dataset_audit.json`. The downloaded raw archive and extracted data remain under `data/raw/`, which is excluded from Git by the starter's `.gitignore`.

The machine-readable report includes the archive checksum, dataset identity, profile dimensions, metadata columns, and mapping quality counts. It is generated from the downloaded archive and workbook, not from synthetic data.
