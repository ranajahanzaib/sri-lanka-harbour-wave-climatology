# Scientific methodology

## Significant wave height and field semantics

The harbour source's field is retained as `wave_height_max`; it is displayed as a source value because the public dataset files/card do not fully specify the unit and aggregation semantics. Do not call it the largest individual wave. When WAVERYS/ERA5 native fields are added, use each variable's source metadata to distinguish instantaneous significant wave height, daily mean, daily maximum, and monthly mean.

## Direction

Angles are circular. The reusable circular mean averages sine and cosine components, reports resultant length (R), and suppresses the mean when concentration is too weak. Circular differences use the shortest angular separation. Interpolation operates on vector components. Source direction is preserved as delivered. The `from` to propagation conversion is only applied when metadata establish a from-direction convention; propagation components are eastward (u=\sin\theta) and northward (v=\cos\theta).

## Harbour sampling

The current registry supplies land and sea-point coordinates, not actual coordinates of sampled model grid cells. The present marine dataset contains point summaries and no gridded mask. Therefore no grid distance, land-aware interpolation, or offshore-cell selection is claimed by this application. The reusable nearest-ocean-cell helper uses a supplied ocean mask and configurable maximum distance, but must be wired to an inspected gridded source before use.

## Time, seasons, and snapshot policy

Subdaily fields should be stored in UTC and local-day analysis should use `Asia/Colombo` boundaries. The current harbour rows are already local-date summaries; no hourly records are manufactured from them. Seasonal groups are March–April (first inter-monsoon), May–September (southwest monsoon), October–November (second inter-monsoon), and December–February (northeast monsoon). December assigns to the Northeast monsoon season year that begins in December; January/February retain the prior December's season year.

Forecast rows retain all source snapshots. `latest`, `earliest`, `same-day`, and fixed lead-day selection are available in the processing methods. As-issued reconstruction is rejected without issuance timestamps. A selected forecast snapshot contributes at most one value for a site/model/valid-day group.

## Descriptive outputs and limitations

The UI computes sample means, empirical interpolated quantiles, circular directional summaries and matched site-day differences from available rows. The Python library also includes a circular moving-block bootstrap interval for sample means and a coverage-aware monthly anomaly helper; these are not published as atlas results. Trend confidence intervals, serial-dependence-adjusted trends, 30-year normals, return levels, a complete uncertainty budget, and a validated storm-event catalogue are not available. Daily threshold episodes are limited to consecutive available days; a missing day splits episodes. These records are not enough for extreme-value return periods or robust attribution.

Model differences are not accuracy metrics without independent observations. Modelled data sources may share upstream inputs. Quantitative comparisons require verified compatible definitions, units, temporal support, grids, completeness rules, and uncertainty documentation.
