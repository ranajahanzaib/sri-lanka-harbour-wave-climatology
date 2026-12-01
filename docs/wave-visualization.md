# Wave visualization

The atlas plots a real geoBoundaries ADM0 outline and the published registry's sea-point coordinates. Site marker sizes are scaled against the available source values on the selected local date. Selecting a site updates its actual source series; changing a date updates the map's displayed values. The time machine animates through available date records, not interpolated hourly fields.

There is no animated directional wave-trace layer in this local subset: the source is a set of daily point summaries, not a spatial vector field, and its directional convention is not described well enough to animate propagation safely. No current visualization should be interpreted as a continuous ocean forecast or navigation product.

When WAVERYS fields are acquired, a spatial wave visualization should use actual model grid values, source direction metadata, land-aware masks, and an explicit rendering method. It should distinguish source directions from propagation directions, show model cadence, display selected timestamps, and expose sampled model coordinates. Never fill a missing spatial field with stylized invented currents or swells.
