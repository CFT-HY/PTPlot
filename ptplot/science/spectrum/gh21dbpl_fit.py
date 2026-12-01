r"""Fit of the double broken power law (DBPL) of Gowling & Hindmarsh (2021) to the Sound Shell Model spectra.

The DBPL is the spectrum of :py:class:`ptplot.science.spectrum.gh21dbpl.GH21dbpl`.
The spectral parameters $\hat{\Omega}_p$, $z_b$, $z_p$ and $b$ of the DBPL are functions of
$v_{\text{wall}}$ and $\alpha_n$, which are found by fitting the DBPL to the Sound Shell Model (SSM) spectra
$\hat{\mathcal{P}}_\text{gw}(z)$ of :gowling_2021:`\ ` eq. 2.14 in :py:data:`SSM_DATA_PATH`.
These spectra were computed by Chloe Gowling with an early version of PTtools for :gowling_2021:`\ ` fig. 3.
The fit follows the script ``parameter_dependence/fit_power_gw_scaled_to_obs_ssm.py``
of the ``fisher_analysis`` repository of :gowling_2021:`\ `.

The arXiv version (v1) and the JCAP version (v2) of :gowling_2021:`\ ` have the same fit parameters
(within $3 \cdot 10^{-5}$), but a different measure of the fit quality, see :py:func:`delta2`.
In the ``fisher_analysis`` repository, the fit of v1 is
``parameter_dependence/fit_dbl_brkn_4_pgw16_11_20_params50_51_log_alpha_vw.npz``
(identical to the file of the same name in ``original_data/fit_comparision``),
and that of v2 is ``original_data/fit_comparision/fit_dbl_brkn_4_pgw16_11_20_params50_51_log_alpha_vw_correction.npz``,
created by ``original_data/fit_comparision/fit_power_gw_scaled_to_obs_ssm.py``.
The figures of the article (fig. 3 and fig. 11) of v2 were plotted from the latter.
:py:func:`cached_dbpl_fit` reproduces the fit of v2, including $\delta_\mathcal{P}^2$.
"""


import dataclasses
import functools
import logging
import os
from pathlib import Path
import tempfile
import typing as tp

import numpy as np
from numpy.lib.npyio import NpzFile
from pttools.speedup import njit
from pttools.utils.system import pttools_version
from scipy.interpolate import RegularGridInterpolator
from scipy.optimize import curve_fit

from ptplot.science.const import CS0
import ptplot.science.type_hints as th
from ptplot.science.type_hints import FloatOrArr
from ptplot.science.utils import ptplot_version

__all__ = [
    "SSM_DATA_PATH",
    "SSM_FIT_PATH",
    "GH21dbplFit",
    "M",
    "cached_dbpl_fit",
    "data_key",
    "data_points",
    "delta2",
    "fit_dbpl_to_ssm",
    "m",
]

logger: logging.Logger = logging.getLogger(__name__)

#: SSM spectra $\hat{\mathcal{P}}_\text{gw}(z)$ of :gowling_2021:`\ ` on a grid of
#: 51 linearly spaced $v_{\text{wall}} \in [0.4, 0.9]$, 50 logarithmically spaced $\alpha_n \in [0.01, 0.5]$
#: and 100 logarithmically spaced $z \in [1, 1000]$.
#: The spectra are stored with the keys ``vw{v_wall}al{alpha_n}``, where the dots are replaced with underscores.
SSM_DATA_PATH: Path = Path(__file__).resolve().parent / "pgw16_11_20_params50_51_log_alpha_vw.npz"
#: Cache file of :py:func:`cached_dbpl_fit`, which is created on the first use,
#: as fitting the whole grid takes some time.
#: It is recreated when the version of PTPlot or PTtools changes, and removed by ``install_requirements.sh``.
SSM_FIT_PATH: Path = SSM_DATA_PATH.with_name("gh21dbpl_fit.npz")


@dataclasses.dataclass(frozen=True, slots=True)
class GH21dbplFit:
    r"""Best-fit DBPL parameters on a grid of $v_{\text{wall}}$ and $\alpha_n$.

    The data is stored in the format of :py:class:`scipy.interpolate.RegularGridInterpolator`,
    with the grid :py:attr:`points` $(\ln \alpha_n, v_{\text{wall}})$ and the :py:attr:`values`
    indexed as ``[alpha_n, v_wall, parameter]``.
    The parameters are those of :py:attr:`PARAMETERS`.
    $\hat{\Omega}_p$, $z_b$ and $z_p$ are stored as logarithms, as they are interpolated logarithmically.
    The 2D arrays of the parameters given by the properties are indexed as ``[alpha_n, v_wall]``.
    """

    #: Names of the parameters in the last axis of :py:attr:`values`
    PARAMETERS: tp.ClassVar[tuple[str, ...]] = ("ln_omega_p_hat", "ln_zb", "ln_zp", "b", "delta2")

    #: $\alpha_n$, transition strengths of the grid
    alpha_ns: th.FloatArr1D
    #: $v_{\text{wall}}$, wall speeds of the grid
    v_walls: th.FloatArr1D
    #: Values of the parameters of :py:attr:`PARAMETERS` on the grid, indexed as ``[alpha_n, v_wall, parameter]``
    values: th.FloatArr3D

    def __post_init__(self) -> None:
        """Validate the shape of :py:attr:`values`."""
        shape = (self.alpha_ns.size, self.v_walls.size, len(self.PARAMETERS))
        if self.values.shape != shape:
            raise ValueError(f"The values should have the shape {shape}, got {self.values.shape}.")

    @property
    def b(self) -> th.FloatArr2D:
        r"""$b$, spectral slope between the breaks."""
        return self.values[..., 3]

    @property
    def delta2(self) -> th.FloatArr2D:
        r"""$\delta_\mathcal{P}^2$, mean squared relative deviation of the fit.

        This is that of :gowling_2021:`\ ` eq. B.1,
        as in fig. 11 of the JCAP version (v2) of the article, see :py:func:`delta2`.
        """
        return self.values[..., 4]

    @classmethod
    def from_parameters(
            cls,
            alpha_ns: th.FloatArr1D,
            v_walls: th.FloatArr1D,
            omega_p_hat: th.FloatArr2D,
            zb: th.FloatArr2D,
            zp: th.FloatArr2D,
            b: th.FloatArr2D,
            delta2: th.FloatArr2D) -> "GH21dbplFit":
        r"""Create the fit from 2D arrays of the parameters, indexed as ``[alpha_n, v_wall]``.

        :param alpha_ns: $\alpha_n$, transition strengths of the grid
        :param v_walls: $v_{\text{wall}}$, wall speeds of the grid
        :param omega_p_hat: $\hat{\Omega}_p$, peak value of $\hat{\mathcal{P}}_\text{gw}$
        :param zb: $z_b$, $z$ of the lower break
        :param zp: $z_p$, $z$ of the peak
        :param b: $b$, spectral slope between the breaks
        :param delta2: $\delta_\mathcal{P}^2$, mean squared relative deviation of the fit, see :py:func:`delta2`
        :return: The fit
        """
        values = np.stack((np.log(omega_p_hat), np.log(zb), np.log(zp), b, delta2), axis=-1)
        return cls(alpha_ns=alpha_ns, v_walls=v_walls, values=values)

    def in_range(self, v_wall: float, alpha_n: float) -> bool:
        r"""Whether the point is within the grid."""
        return bool(
            self.v_walls[0] <= v_wall <= self.v_walls[-1] and self.alpha_ns[0] <= alpha_n <= self.alpha_ns[-1]
        )

    def interpolate(self, v_wall: float, alpha_n: float) -> tuple[float, float, float, float]:
        r"""Interpolate the DBPL parameters linearly on the $(\log \alpha_n, v_{\text{wall}})$ plane.

        $\hat{\Omega}_p$, $z_b$ and $z_p$ are interpolated logarithmically, and $b$ linearly.
        Points outside the grid are moved to its closest edge, with a warning.

        :param v_wall: $v_{\text{wall}}$, wall speed
        :param alpha_n: $\alpha_n$, transition strength
        :return: $\hat{\Omega}_p$, $z_b$, $z_p$, $b$
        """
        v_wall_clip = np.clip(v_wall, self.v_walls[0], self.v_walls[-1])
        alpha_n_clip = np.clip(alpha_n, self.alpha_ns[0], self.alpha_ns[-1])
        if not self.in_range(v_wall, alpha_n):
            logger.warning(
                "The given v_wall=%s, alpha_n=%s are outside the grid "
                "v_wall=[%s, %s], alpha_n=[%s, %s] of the GH21dbpl SSM fit. "
                "Using the values at the closest edge of the grid: v_wall=%s, alpha_n=%s.",
                v_wall, alpha_n,
                self.v_walls[0], self.v_walls[-1],
                self.alpha_ns[0], self.alpha_ns[-1],
                v_wall_clip, alpha_n_clip
            )
        point = (np.log(alpha_n_clip), v_wall_clip)
        log_omp, log_zb, log_zp, b = RegularGridInterpolator(self.points, self.values[..., :4])(point)
        return float(np.exp(log_omp)), float(np.exp(log_zb)), float(np.exp(log_zp)), float(b)

    @property
    def omega_p_hat(self) -> th.FloatArr2D:
        r"""$\hat{\Omega}_p$, peak value of $\hat{\mathcal{P}}_\text{gw}$."""
        return np.exp(self.values[..., 0])

    @property
    def points(self) -> tuple[th.FloatArr1D, th.FloatArr1D]:
        r"""$(\ln \alpha_n, v_{\text{wall}})$, grid points of :py:class:`scipy.interpolate.RegularGridInterpolator`."""
        return np.log(self.alpha_ns), self.v_walls

    @property
    def rb(self) -> th.FloatArr2D:
        r"""$r_b = z_b / z_p$, ratio of the break frequencies."""
        return np.exp(self.values[..., 1] - self.values[..., 2])

    @property
    def zb(self) -> th.FloatArr2D:
        r"""$z_b$, $z$ of the lower break."""
        return np.exp(self.values[..., 1])

    @property
    def zp(self) -> th.FloatArr2D:
        r"""$z_p$, $z$ of the peak."""
        return np.exp(self.values[..., 2])


@functools.cache
def _cached_dbpl_fit(data_path: Path, fit_path: Path) -> GH21dbplFit:
    """Implementation of :py:func:`cached_dbpl_fit`, which takes the paths as resolved :py:class:`pathlib.Path` objects.

    The paths are resolved in :py:func:`cached_dbpl_fit` so that the in-memory cache does not depend on their type.
    """
    fields = [field.name for field in dataclasses.fields(GH21dbplFit)]
    version = f"{ptplot_version()}-{pttools_version()}"
    if fit_path.exists():
        try:
            with np.load(fit_path) as data:
                if str(data["version"]) == version:
                    return GH21dbplFit(**{field: data[field] for field in fields})
                logger.info(
                    "The GH21dbpl fit in %s is for the versions %s, but the current versions are %s. Fitting again.",
                    fit_path, data["version"], version
                )
        except (OSError, KeyError, ValueError):
            logger.exception("Could not load the GH21dbpl fit from %s. Fitting again.", fit_path)
    logger.info("Fitting the GH21dbpl parameters to the SSM spectra. This takes a few seconds.")
    with np.load(data_path) as data:
        fit = fit_dbpl_to_ssm(data)
    # The file is written atomically, as multiple processes may be fitting simultaneously.
    tmp_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(dir=fit_path.parent, suffix=".npz", delete=False) as file:
            tmp_path = Path(file.name)
            np.savez(file, version=version, **{field: getattr(fit, field) for field in fields})
        tmp_path.replace(fit_path)
    except OSError:
        logger.exception("Could not save the GH21dbpl fit to %s.", fit_path)
        if tmp_path is not None:
            tmp_path.unlink(missing_ok=True)
    return fit


def cached_dbpl_fit(
        data_path: str | os.PathLike[str] = SSM_DATA_PATH,
        fit_path: str | os.PathLike[str] = SSM_FIT_PATH) -> GH21dbplFit:
    r"""DBPL fit to the SSM spectra, see :py:func:`fit_dbpl_to_ssm`.

    The result is cached in memory and in ``fit_path``,
    where it is stored in the format of :py:class:`GH21dbplFit`, with its fields as the keys.
    The cache file is recreated when the version of PTPlot or PTtools changes.

    :param data_path: Path to the SSM spectra in the format of :py:data:`SSM_DATA_PATH`
    :param fit_path: Path to the cache file of the fit
    :return: The best-fit parameters
    """
    return _cached_dbpl_fit(data_path=Path(data_path).resolve(), fit_path=Path(fit_path).resolve())


def data_key(v_wall: float, alpha_n: float) -> str:
    r"""Key of the SSM spectrum of $v_{\text{wall}}$ and $\alpha_n$ in the format of :py:data:`SSM_DATA_PATH`.

    The values are written with :py:func:`str`, and the dots are replaced with underscores,
    e.g. ``vw0_4al0_01`` for $v_{\text{wall}} = 0.4$ and $\alpha_n = 0.01$.
    The values have to be exactly those of the grid of the data file, i.e. ``vw_list`` and ``alpha_list``.
    """
    return f"vw{v_wall}al{alpha_n}".replace(".", "_")


def data_points(data: NpzFile) -> tuple[th.FloatArr1D, th.FloatArr1D]:
    r"""$(v_{\text{wall}}, \alpha_n)$ points for which the data file has a spectrum.

    :param data: SSM spectra in the format of :py:data:`SSM_DATA_PATH`, opened with :py:func:`numpy.load`
    :return: $v_{\text{wall}}$ and $\alpha_n$ of the points
    """
    keys = set(data.files)
    points = [
        (v_wall, alpha_n)
        for v_wall in data["vw_list"] for alpha_n in data["alpha_list"]
        if data_key(v_wall, alpha_n) in keys
    ]
    v_walls, alpha_ns = np.array(points).T
    return v_walls, alpha_ns


def delta2(z: th.FloatArr1D, p_fit: th.FloatArr1D, p_ssm: th.FloatArr1D) -> np.float64:
    r"""$\delta_\mathcal{P}^2$, mean squared relative deviation of a fit from the SSM spectrum.

    $$\delta_\mathcal{P}^2 = \int \frac{dz}{z}
    \left( \frac{\hat{\mathcal{P}}_\text{gw}^\text{fit}(z) - \hat{\mathcal{P}}_\text{gw}^\text{ssm}(z)}
    {\hat{\mathcal{P}}_\text{gw}^\text{ssm}(z)} \right)^2$$
    :gowling_2021:`\ ` eq. B.1, evaluated for the best-fit parameters with the trapezoidal rule in $\ln z$.

    This is the $\delta_\mathcal{P}^2$ of fig. 11 of the JCAP version (v2) of :gowling_2021:`\ `.
    Fig. 11 of the arXiv version (v1) shows instead
    $$\frac{1}{N} \int dz
    \left( \frac{\hat{\mathcal{P}}_\text{gw}^\text{fit}(z) - \hat{\mathcal{P}}_\text{gw}^\text{ssm}(z)}
    {\hat{\mathcal{P}}_\text{gw}^\text{ssm}(z)} \right)^2$$
    over the $N$ fitted points, even though eq. B.1 of v1 is the same as that of v2.
    It is typically an order of magnitude smaller than $\delta_\mathcal{P}^2$.
    The fit parameters of the two versions are the same.

    :param z: $z = kR_*$, in increasing order
    :param p_fit: $\hat{\mathcal{P}}_\text{gw}^\text{fit}(z)$, fitted spectrum
    :param p_ssm: $\hat{\mathcal{P}}_\text{gw}^\text{ssm}(z)$, SSM spectrum
    :return: $\delta_\mathcal{P}^2$
    """
    return np.trapezoid(((p_fit - p_ssm) / p_ssm)**2, np.log(z))


def fit_dbpl_to_ssm(
        data: NpzFile,
        zb0: float = 1.,
        zp0: float = 10.,
        b0: float = 1.) -> GH21dbplFit:
    r"""Fit the DBPL to the SSM spectra $\hat{\mathcal{P}}_\text{gw}(z)$.

    $$\hat{\mathcal{P}}_\text{gw}^\text{fit}(z) = \hat{\Omega}_p M(z / z_p, z_b / z_p, b)$$
    :gowling_2021:`\ ` eq. 2.15.
    For each $v_{\text{wall}}$ and $\alpha_n$, the points with $\hat{\mathcal{P}}_\text{gw} > \hat{\Omega}_p / 10$
    or $z < 3$ are fitted with the relative errors $\sigma = \hat{\mathcal{P}}_\text{gw}$,
    with $b \geq 0$ for $v_{\text{wall}} < c_s$ and $b \geq -1$ otherwise.
    These are the settings of ``fit_power_gw_scaled_to_obs_ssm.py`` of :gowling_2021:`\ `.
    The result agrees with the fits of both the arXiv version (v1) and the JCAP version (v2) of the article
    within about $2 \cdot 10^{-4}$, and its $\delta_\mathcal{P}^2$ is that of v2, see :py:func:`delta2`.

    Based on ``general_fit_function`` in ``parameter_dependence/fit_power_gw_scaled_to_obs_ssm.py``
    of the ``fisher_analysis`` repository of :gowling_2021:`\ `.

    :param data: SSM spectra in the format of :py:data:`SSM_DATA_PATH`, opened with :py:func:`numpy.load`.
        The file has to stay open during the fit, as the spectra are read from it one at a time.
    :param zb0: $z_{b,0}$, initial guess for $z_b$
    :param zp0: $z_{p,0}$, initial guess for $z_p$
    :param b0: $b_0$, initial guess for $b$
    :return: The best-fit parameters
    """
    v_walls = data["vw_list"]
    alpha_ns = data["alpha_list"]
    z = data["zs"]
    params = np.empty((alpha_ns.size, v_walls.size, 4))
    delta2_grid = np.empty((alpha_ns.size, v_walls.size))

    def model(z_: th.FloatArr1D, omp: float, zb: float, zp: float, b: float) -> th.FloatArr1D:
        return omp * M(s=z_ / zp, rb=zb / zp, b=b)

    for i, alpha_n in enumerate(alpha_ns):
        for j, v_wall in enumerate(v_walls):
            p_gw = data[data_key(v_wall, alpha_n)]
            peak = p_gw.max()
            fit_points = np.logical_or(p_gw > peak / 10, z < 3)  # noqa: PLR2004
            z_fit = z[fit_points]
            p_points = p_gw[fit_points]
            # The intermediate steps of the fit may go to parameters for which the model is invalid.
            with np.errstate(invalid="ignore"):
                params[i, j], _ = curve_fit(
                    model, z_fit, p_points,
                    p0=[peak, zb0, zp0, b0],
                    sigma=p_points,
                    bounds=([0, 0, 0, 0 if v_wall < CS0 else -1], np.inf),  # As in general_fit_function
                    maxfev=5000
                )
            delta2_grid[i, j] = delta2(z=z_fit, p_fit=model(z_fit, *params[i, j]), p_ssm=p_points)

    return GH21dbplFit.from_parameters(
        alpha_ns=alpha_ns, v_walls=v_walls,
        omega_p_hat=params[..., 0], zb=params[..., 1], zp=params[..., 2], b=params[..., 3],
        delta2=delta2_grid
    )


@njit(cache=True)
def m[T: FloatOrArr](rb: T | float, b: T | float) -> T:
    r"""Value $m$ used in the spectral shape function $M(s)$.

    $$m = \frac{9 r_b^4 + b}{r_b^4 + 1}$$
    :gowling_2021:`\ ` eq. 2.17.
    With $b = 1$, this reduces to
    :gw_pt_ssm:`\ ` p. 22.

    :param rb: $r_b$, ratio of the break frequencies
    :param b: $b$, spectral slope between the breaks
    :return: $m$
    """
    return (9 * rb**4 + b) / (rb**4 + 1)  # pyrefly: ignore[bad-return]


@njit(cache=True)
def M[T: FloatOrArr](s: T, rb: FloatOrArr, b: FloatOrArr = 1.) -> T:
    r"""Spectral shape of the GW power spectrum.

    $$M(s, r_b, b) = s^9
    \left( \frac{1 + r_b^4}{r_b^4 + s^4} \right)^\frac{9 - b}{4}
    \left( \frac{b + 4}{b + 4 - m + ms^2} \right)^\frac{b + 4}{2}$$
    This formula is a fit to the Sound Shell Model power spectrum.
    :gowling_2021:`\ ` eq. 2.16
    With $b = 1$, this reduces to
    :gw_pt_ssm:`\ ` eq. 5.7

    :param s: Frequency $s$ relative to the peak frequency
    :param rb: $r_b$, ratio of the break frequencies
    :param b: $b$ defines the spectral slope between the two breaks in the spectrum
    :return: Spectral shape $M(s, r_b, b)$
    """
    m_ = m(rb=rb, b=b)
    return (
        s**9  # pyrefly: ignore[bad-return]
        * ((1 + rb**4) / (rb**4 + s**4)) ** ((9 - b) / 4)
        * ((b + 4) / (b + 4 - m_ + m_ * s**2)) ** ((b + 4) / 2)
    )
