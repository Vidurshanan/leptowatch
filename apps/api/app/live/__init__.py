"""Live data layer: fetch, cache and describe the inputs the dashboard shows.

Everything here is designed to fail safely: if a source cannot be reached, the last good copy on
disk is used and its age is reported, so the dashboard never shows stale data as if it were new.
"""
