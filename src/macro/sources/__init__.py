from .base import Source, SourceError
from .others import BCCh, FRED, IMF_WEO, WorldBank
from .sdmx import BIS, OECD

REGISTRY: dict[str, type[Source]] = {
    cls.name: cls for cls in (BIS, OECD, IMF_WEO, WorldBank, FRED, BCCh)
}

__all__ = ["REGISTRY", "Source", "SourceError"]
