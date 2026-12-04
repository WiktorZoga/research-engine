"""Load role contracts and procedure cards from the installed distribution."""
from functools import lru_cache
from importlib.resources import files


def role_names():
    return sorted(item.name.removesuffix(".md") for item in files("rengine").joinpath("roles").iterdir()
                  if item.name.endswith(".md"))


@lru_cache(maxsize=None)
def instructions_for(role):
    if role not in role_names():
        raise ValueError(f"Unknown role {role}")
    source = files("rengine").joinpath("roles", f"{role}.md").read_text(encoding="utf-8")
    if source.startswith("<!--"):
        source = source.split("-->", 1)[1]
    # The first heading identifies the resource for readers.
    return "\n".join(source.strip().splitlines()[1:]).strip()
