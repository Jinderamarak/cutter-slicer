from fastapi import Request

from .cutters.service import Cutters
from .drawings.service import Drawings
from .printing.service import Prints
from .scanning.service import Scans
from .slicing.profiles import Profiles
from .slicing.slices import Slices


def drawings_of(request: Request) -> Drawings:
    return request.app.state.drawings


def cutters_of(request: Request) -> Cutters:
    return request.app.state.cutters


def profiles_of(request: Request) -> Profiles:
    return request.app.state.profiles


def prints_of(request: Request) -> Prints:
    return request.app.state.prints


def scans_of(request: Request) -> Scans:
    return request.app.state.scans


def slices_of(request: Request) -> Slices:
    return request.app.state.slices
