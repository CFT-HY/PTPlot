"""Utilities for PTPlot science module."""

import importlib.metadata
import logging
from pathlib import Path
import typing as tp

from dulwich.errors import NotGitRepository
from dulwich.porcelain import describe
from dulwich.repo import Repo
import numpy as np
from pttools.bubble.energy_budget import ubarf_approx
from pttools.models import Model
from pttools.ssm.nucleation import r_star as r_star_func
from pttools.utils.system import pyproject_version

from ptplot import PTPLOT_DIR
from ptplot.science import const
import ptplot.science.type_hints as th

__all__ = [
    "GIT_DESCRIPTION",
    "HAVE_GITVER",
    "PTPLOT_REPO_DIR",
    "atleast_2d",
    "atleast_2d_single",
    "axis_stats",
    "log_range",
    "ptplot_version",
    "ubarf_rstar_from_alpha_beta",
]

logger: logging.Logger = logging.getLogger(__name__)

GIT_DESCRIPTION: str = "unknown"
HAVE_GITVER: bool = False
#: PTPlot repository directory
PTPLOT_REPO_DIR: Path | None = PTPLOT_DIR.parent if (PTPLOT_DIR.parent / "pyproject.toml").is_file() else None

try:
    # The repository is closed explicitly, as describe() does not close a repository that it is given,
    # and the unclosed pack files would give ResourceWarnings.
    repo: Repo
    with Repo.discover(PTPLOT_DIR) as repo:
        GIT_DESCRIPTION = describe(repo)
    HAVE_GITVER = True
except NotGitRepository as err:
    logger.exception("Could not load git repository info.", exc_info=err)


@tp.overload
def atleast_2d(values: th.FloatOrArrOrList1D2D, /) -> th.ArrOrListOfArrs: ...


@tp.overload
def atleast_2d(*args: th.FloatOrArrOrList1D2D) -> list[th.ArrOrListOfArrs]: ...


def atleast_2d(*args: th.FloatOrArrOrList1D2D) -> th.ArrOrListOfArrs | list[th.ArrOrListOfArrs]:
    """Convert one or several of these to a 2D Numpy array: a scalar, 1D array or 2D array.

    You can convert multiple arguments at once, and the output will be a list of 2D numpy arrays.
    Similar to numpy.atleast_2d, but supports nested lists with varying lengths.
    """
    num_args = len(args)
    if not num_args:
        raise ValueError("At least one argument is required.")
    if num_args == 1:
        return atleast_2d_single(args[0])
    return [atleast_2d_single(values) for values in args]


def atleast_2d_single(values: th.FloatOrArrOrList1D2D) -> th.ArrOrListOfArrs:  # noqa: PLR0911
    """Convert a scalar, 1D array or 2D array to a Numpy array."""
    if isinstance(values, np.ndarray):
        if values.ndim == 0:
            return np.array([[values]])
        if values.ndim == 1:
            return np.array([values])
        return values
    if np.isscalar(values):
        return np.array([[values]])
    # The scalars and arrays have been handled above, so only the lists are left.
    values_list = tp.cast("list[float] | list[list[float]] | list[th.FloatArr1D]", values)
    if np.isscalar(values_list[0]):
        return np.array([values_list])
    nested = tp.cast("list[list[float]] | list[th.FloatArr1D]", values_list)
    # If the data has a regular shape, convert it to a 2D numpy array.
    if np.all([len(sub_values) == len(nested[0]) for sub_values in nested]):
        return np.array(nested)
    return [np.array(sub_values) for sub_values in nested]


def axis_stats(name: str, values: th.FloatArr1D) -> str:
    """Statistics of a grid axis: number of points, range and spacing.

    The spacing is detected as linear, logarithmic or irregular.

    :param name: Name of the axis
    :param values: Values of the axis, in increasing order, at least two
    :return: The statistics as text
    """
    if np.allclose(np.diff(values), values[1] - values[0]):
        spacing = f"linear, step {values[1] - values[0]:.4g}"
    elif np.allclose(values[1:] / values[:-1], values[1] / values[0]):
        spacing = f"logarithmic, ratio {values[1] / values[0]:.4g}"
    else:
        spacing = "irregular"
    return f"{name}: {values.size} points in [{values[0]:.4g}, {values[-1]:.4g}], {spacing}"


def log_range(
        x: th.FloatOrArrOrList1D2D,
        default: th.FloatArr1D,
        size: int | None = None,
        range_min: float | None = None,
        range_max: float | None = None) -> th.FloatArr1D:
    """Get a logarithmic range that covers the values in x, but is not smaller than the default range.

    :param x: Values to be covered
    :param default: Default range
    :param size: Number of points in the range, defaults to the size of the default range
    :param range_min: Minimum of the range. If given, it's used instead of the minimum of x and the default range,
        and the values of x below it are not covered.
    :param range_max: Maximum of the range. If given, it's used instead of the maximum of x and the default range,
        and the values of x above it are not covered.
    :return: Logarithmically spaced range
    :raises ValueError: If the size is smaller than 2, or the range is not positive and increasing
    """
    if size is None:
        size = default.size
    elif size < 2:  # noqa: PLR2004
        raise ValueError(f"The size of the range must be at least 2. Got: {size}")

    x_min: float
    x_max: float
    if np.isscalar(x):
        x_min = x_max = tp.cast("float", x)
    elif isinstance(x, list):
        x_min = tp.cast(float, np.nanmin([np.nanmin(sub_x) for sub_x in x]))
        x_max = tp.cast(float, np.nanmax([np.nanmax(sub_x) for sub_x in x]))
    else:
        x_min = tp.cast(float, np.nanmin(x))
        x_max = tp.cast(float, np.nanmax(x))

    start = min(x_min, default[0]) if range_min is None else range_min
    stop = max(x_max, default[-1]) if range_max is None else range_max
    if not 0 < start < stop:
        raise ValueError(f"The range must be positive and increasing. Got: {start} - {stop}")
    if start == default[0] and stop == default[-1] and size == default.size:
        return default
    return np.logspace(np.log10(start), np.log10(stop), size)


def ptplot_version() -> str:
    """Get version of the installed PTPlot package or repository, or "unknown" if the version is not found."""
    try:
        return importlib.metadata.version("ptplot-gw")
    except importlib.metadata.PackageNotFoundError:
        return pyproject_version(PTPLOT_REPO_DIR)


def ubarf_rstar_from_alpha_beta(
        v_wall: th.FloatOrArrOrListOfArr1D,
        alpha_n: th.FloatOrArrOrListOfArr1D,
        beta_tilde: th.FloatOrArrOrListOfArr1D,
        labels: th.StrOrListOrNestedList | None,
        model: Model | None = None,
        cs: float = const.CS0,
        adiabatic_index: float = const.DEFAULT_ADIABATIC_INDEX,
        legacy_nucleation_cs_max: bool = False) -> tuple[
            th.ArrOrListOfArrs,
            th.ArrOrListOfArrs,
            th.ArrOrListOfArrs,
            th.StrOrListOrNestedList | None]:
    r"""Convert $\alpha_n$ and $\frac{\beta}{H}$ to $\bar{U}_f$ and $R_*$."""
    # Ensure that input values are 2D arrays
    v_wall, alpha_n, beta_tilde = atleast_2d(v_wall, alpha_n, beta_tilde)
    if labels:
        if isinstance(labels, str):
            labels = [[labels]]
        elif isinstance(labels[0], str):
            labels = [labels]

    ubarf = [
        np.array([
            ubarf_approx(v_wall=vw, alpha_n=al, model=model, cs=cs, adiabatic_index=adiabatic_index)
            for vw, al in zip(v_wall_set, alpha_n_set, strict=True)
        ])
        for v_wall_set, alpha_n_set in zip(v_wall, alpha_n, strict=True)
    ]
    r_star = [
        np.array([
            r_star_func(
                beta_tilde=bt, v_wall=vw,
                legacy_cs=cs if legacy_nucleation_cs_max else None
            ) for bt, vw in zip(beta_tilde_set, v_wall_set, strict=True)
        ])
        for beta_tilde_set, v_wall_set in zip(beta_tilde, v_wall, strict=True)
    ]
    return v_wall, ubarf, r_star, labels


# def xy_log_ranges(x: th.FloatArr1D, y: th.FloatArr1D, x_range_default: th.FloatArr1D, y_range_default: th.FloatArr1D):
#     return log_range(x, x_range_default), log_range(y, y_range_default)
