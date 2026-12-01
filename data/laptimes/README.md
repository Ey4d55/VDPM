# Measured qualifying lap times, 2014-2019

`qualifying_2014_2019.csv` is derived from the TUMFTM f1-timing-database
(<https://github.com/TUMFTM/f1-timing-database>, commit 9eaad9c), which is
largely based on the Ergast Motor Racing Developer API. It was produced by
`scripts/extract_laptimes.py` and contains, per race, the fastest lap set in
any qualifying session and the best lap of the driver who qualified first.

License: Creative Commons Attribution-NonCommercial-ShareAlike 3.0 Unported
(CC BY-NC-SA 3.0), as for the source database. This file is shared under the
same license. Attribution: A. Heilmeier et al., TUM Institute of Automotive
Technology; Ergast Motor Racing Developer API.

The values are used only to check that the reference lap-time model produces
realistic lap times (manuscript Sec. 6.3). They are not used to calibrate VDPM.
