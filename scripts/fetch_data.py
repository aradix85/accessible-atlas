"""Kept so an existing checkout keeps working.

The fetcher moved into the package and is installed as ``atlas-data``.
Before that it lived only in scripts/, which pip does not install, so a
pip-installed copy had no way to fetch the data it needs.
"""

from accessibleatlas.data.fetch import main

if __name__ == "__main__":
    main()
