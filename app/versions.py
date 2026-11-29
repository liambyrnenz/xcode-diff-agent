def normalise_version(version: str) -> str:
    """Give a bare major version its ".0", so "26" and "26.0" match."""
    version = version.strip()
    return f"{version}.0" if version.isdecimal() else version
